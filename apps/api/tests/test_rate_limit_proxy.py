"""Identification du client derrière un proxy : l'IP limitée ne doit pas être falsifiable."""

from collections.abc import Iterator

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from recrutement_api.core.config import Settings, get_settings
from recrutement_api.core.rate_limit import rate_limit, reset_rate_limits

MAX_REQUESTS = 2


@pytest.fixture(autouse=True)
def _clean_limiter() -> Iterator[None]:
    reset_rate_limits()
    yield
    reset_rate_limits()


def _client(trusted_proxy_hops: int) -> TestClient:
    settings = Settings(
        app_env="development",
        database_url="postgresql+psycopg://unused:unused@localhost/unused",
        trusted_proxy_hops=trusted_proxy_hops,
    )
    app = FastAPI()

    @app.get(
        "/limited",
        dependencies=[Depends(rate_limit("test", max_requests=MAX_REQUESTS))],
    )
    def limited() -> dict[str, bool]:
        return {"ok": True}

    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def _statuses(client: TestClient, forwarded: list[str]) -> list[int]:
    return [
        client.get("/limited", headers={"X-Forwarded-For": value}).status_code
        for value in forwarded
    ]


def test_forged_forwarded_for_does_not_bypass_limit_behind_one_proxy() -> None:
    forged = [f"10.0.0.{i}, 203.0.113.7" for i in range(3)]
    assert _statuses(_client(1), forged) == [200, 200, 429]


def test_forged_forwarded_for_does_not_bypass_limit_on_fly() -> None:
    # Fly ajoute « <client>, <IP de l'app> » à droite de la valeur envoyée par le client.
    forged = [f"10.0.0.{i}, 203.0.113.7, 66.241.0.1" for i in range(3)]
    assert _statuses(_client(2), forged) == [200, 200, 429]


def test_distinct_clients_behind_proxy_have_separate_quotas() -> None:
    clients = [f"203.0.113.{i}, 66.241.0.1" for i in range(3)]
    assert _statuses(_client(2), clients) == [200, 200, 200]


def test_chain_shorter_than_expected_is_still_limited() -> None:
    assert _statuses(_client(2), ["203.0.113.7"] * 3) == [200, 200, 429]


def test_trusted_proxy_hops_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        _client(0)
