"""Tests unitaires et d'intégration du module entretiens (BE-08, RG-19 à RG-22, Option B)."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlmodel import Session, select

from recrutement_api.core.db import get_engine, get_session
from recrutement_api.modules.entretiens import service
from recrutement_api.modules.entretiens.models import (
    AvailabilitySlot,
    CandidateSlotToken,
    EvaluationAssignment,
    StatutEntretien,
    StatutEvaluationAssignment,
    StatutProposedSlot,
)
from recrutement_api.modules.entretiens.ports import (
    ActorContext,
    CandidatureRef,
    get_audit_port,
    get_candidature_port,
    get_competence_port,
    get_current_actor,
    get_notification_port,
    get_optional_actor,
)


@dataclass
class RecordedAudit:
    action: str
    entity_id: int
    old_status: str | None
    new_status: str | None
    motif: str | None
    via_ia: bool
    metadata: dict[str, Any]


@dataclass
class RecordedNotification:
    event_type: str
    entretien_id: int
    candidature_id: int
    old_debut: datetime | None
    new_debut: datetime | None
    evaluator_ids: list[int]
    has_token: bool


class FakeAuditAdapter:
    def __init__(self) -> None:
        self.events: list[RecordedAudit] = []

    def record_event(
        self,
        session: Session,
        *,
        action: str,
        entity_type: str,
        entity_id: int,
        actor: ActorContext,
        old_status: str | None = None,
        new_status: str | None = None,
        motif: str | None = None,
        demande_id: int | None = None,
        offre_id: int | None = None,
        fiche_version_id: int | None = None,
        via_ia: bool = False,
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        self.events.append(
            RecordedAudit(
                action=action,
                entity_id=entity_id,
                old_status=old_status,
                new_status=new_status,
                motif=motif,
                via_ia=via_ia,
                metadata=dict(metadata) if metadata else {},
            )
        )


class FakeCompetenceAdapter:
    def __init__(self, levels_by_evaluator: dict[int, dict[str, int]]) -> None:
        self.levels_by_evaluator = levels_by_evaluator

    def get_evaluator_levels(
        self,
        session: Session,
        *,
        evaluator_id: int,
        critere_ids: Sequence[str],
    ) -> Mapping[str, int] | None:
        return self.levels_by_evaluator.get(evaluator_id, {})


class FakeCandidatureAdapter:
    def __init__(self, refs: dict[int, CandidatureRef]) -> None:
        self.refs = refs
        self.status_updates: list[tuple[int, str, bool]] = []

    def get_candidature(
        self,
        session: Session,
        candidature_id: int,
    ) -> CandidatureRef | None:
        return self.refs.get(candidature_id)

    def update_statut(
        self,
        session: Session,
        *,
        candidature_id: int,
        new_statut: str,
        actor: ActorContext,
        via_ia: bool = False,
        motif: str | None = None,
    ) -> None:
        self.status_updates.append((candidature_id, new_statut, via_ia))


class FakeNotificationAdapter:
    def __init__(self) -> None:
        self.notifications: list[RecordedNotification] = []

    def notify_entretien_event(
        self,
        session: Session,
        *,
        event_type: str,
        entretien_id: int,
        candidature_id: int,
        old_debut: datetime | None = None,
        old_fin: datetime | None = None,
        new_debut: datetime | None = None,
        new_fin: datetime | None = None,
        evaluator_ids: Sequence[int] = (),
        slot_token: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        self.notifications.append(
            RecordedNotification(
                event_type=event_type,
                entretien_id=entretien_id,
                candidature_id=candidature_id,
                old_debut=old_debut,
                new_debut=new_debut,
                evaluator_ids=list(evaluator_ids),
                has_token=slot_token is not None,
            )
        )


@pytest.fixture
def db_session() -> Iterator[Session]:
    engine = get_engine()
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def audit_spy() -> FakeAuditAdapter:
    return FakeAuditAdapter()


@pytest.fixture
def notif_spy() -> FakeNotificationAdapter:
    return FakeNotificationAdapter()


@pytest.fixture
def comp_spy() -> FakeCompetenceAdapter:
    return FakeCompetenceAdapter(
        {
            50: {"sql": 5, "powerbi": 4},  # Mehdi qualifié
            51: {"sql": 5, "powerbi": 5},  # Remplaçant qualifié
            52: {"sql": 2, "powerbi": 3},  # Non qualifié (< 4)
        }
    )


@pytest.fixture
def cand_spy() -> FakeCandidatureAdapter:
    return FakeCandidatureAdapter(
        {
            1001: CandidatureRef(id=1001, candidat_id=701, offre_id=10, statut="PRESELECTIONNEE"),
            1002: CandidatureRef(id=1002, candidat_id=702, offre_id=10, statut="PRESELECTIONNEE"),
            1003: CandidatureRef(id=1003, candidat_id=703, offre_id=10, statut="PRESELECTIONNEE"),
            1004: CandidatureRef(id=1004, candidat_id=704, offre_id=10, statut="PRESELECTIONNEE"),
            1005: CandidatureRef(id=1005, candidat_id=705, offre_id=10, statut="PRESELECTIONNEE"),
        }
    )


@pytest.fixture
def eval_interne_actor() -> ActorContext:
    return ActorContext(user_id=40, role="evaluateur_interne", email="coord@doxa.test")


@pytest.fixture
def mehdi_actor() -> ActorContext:
    return ActorContext(user_id=50, role="evaluateur", email="mehdi@doxa.test")


@pytest.fixture
def sarah_actor() -> ActorContext:
    return ActorContext(user_id=70, role="candidat", email="sarah@example.test", candidat_id=701)


@pytest.fixture
def api_client(
    app: FastAPI,
    db_session: Session,
    audit_spy: FakeAuditAdapter,
    notif_spy: FakeNotificationAdapter,
    comp_spy: FakeCompetenceAdapter,
    cand_spy: FakeCandidatureAdapter,
) -> Iterator[TestClient]:
    def _override_session() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_audit_port] = lambda: audit_spy
    app.dependency_overrides[get_notification_port] = lambda: notif_spy
    app.dependency_overrides[get_competence_port] = lambda: comp_spy
    app.dependency_overrides[get_candidature_port] = lambda: cand_spy
    with TestClient(app) as test_client:
        yield test_client


def _dt(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def _create_sample_entretien(
    api_client: TestClient,
    *,
    candidature_id: int = 1001,
    candidat_id: int = 701,
    evaluator_id: int = 50,
    day: int = 22,
    hour: int = 14,
) -> dict[str, Any]:
    res = api_client.post(
        "/api/entretiens",
        json={
            "candidature_id": candidature_id,
            "offre_id": 10,
            "offre_version_id": 1,
            "candidat_id": candidat_id,
            "type": "technique",
            "duree_minutes": 60,
            "modalite": "visio",
            "lieu_ou_lien": "https://meet.doxa.test/abc",
            "consignes_candidat": "Préparer un exemple de projet SQL bancaire.",
            "proposed_slots": [
                {
                    "debut": _dt(day, hour).isoformat(),
                    "fin": _dt(day, hour + 1).isoformat(),
                    "is_primary": True,
                },
                {
                    "debut": _dt(day + 1, 10).isoformat(),
                    "fin": _dt(day + 1, 11).isoformat(),
                    "is_primary": False,
                },
                {
                    "debut": _dt(day + 2, 15).isoformat(),
                    "fin": _dt(day + 2, 16).isoformat(),
                    "is_primary": False,
                },
            ],
            "assignments": [
                {"evaluator_id": evaluator_id, "critere_ids": ["sql", "powerbi"]},
            ],
        },
    )
    assert res.status_code == 201
    return dict(res.json())


# ---------------------------------------------------------------------------
# Disponibilités & Anti-chevauchement (RG-20)
# ---------------------------------------------------------------------------


def test_rg_20_availability_slots_prevent_overlap_and_allow_delete(
    app: FastAPI,
    api_client: TestClient,
    mehdi_actor: ActorContext,
) -> None:
    app.dependency_overrides[get_current_actor] = lambda: mehdi_actor

    res_ok = api_client.post(
        "/api/disponibilites",
        json={
            "user_id": mehdi_actor.user_id,
            "debut": _dt(22, 9).isoformat(),
            "fin": _dt(22, 12).isoformat(),
            "disponible": True,
        },
    )
    assert res_ok.status_code == 201
    slot_id = res_ok.json()["id"]

    # Chevauchement refusé (409 Conflict).
    res_overlap = api_client.post(
        "/api/disponibilites",
        json={
            "user_id": mehdi_actor.user_id,
            "debut": _dt(22, 11).isoformat(),
            "fin": _dt(22, 13).isoformat(),
            "disponible": True,
        },
    )
    assert res_overlap.status_code == 409

    # Intervalle inversé refusé (422).
    res_invalid = api_client.post(
        "/api/disponibilites",
        json={
            "user_id": mehdi_actor.user_id,
            "debut": _dt(22, 15).isoformat(),
            "fin": _dt(22, 14).isoformat(),
        },
    )
    assert res_invalid.status_code == 422

    # Un évaluateur ne peut pas modifier les dispos d'un autre évaluateur.
    assert (
        api_client.post(
            "/api/disponibilites",
            json={
                "user_id": 51,
                "debut": _dt(22, 14).isoformat(),
                "fin": _dt(22, 16).isoformat(),
            },
        ).status_code
        == 403
    )

    assert api_client.delete(f"/api/disponibilites/{slot_id}").status_code == 204
    assert api_client.get("/api/disponibilites").json() == []


def test_rg_20_evaluator_cannot_have_two_overlapping_entretiens(
    app: FastAPI,
    api_client: TestClient,
    eval_interne_actor: ActorContext,
) -> None:
    app.dependency_overrides[get_current_actor] = lambda: eval_interne_actor

    _create_sample_entretien(api_client, candidature_id=1001, candidat_id=701, hour=14)

    res_conflict = api_client.post(
        "/api/entretiens",
        json={
            "candidature_id": 1002,
            "offre_id": 10,
            "offre_version_id": 1,
            "candidat_id": 702,
            "type": "technique",
            "duree_minutes": 60,
            "modalite": "presentiel",
            "lieu_ou_lien": "Salle Alger",
            "proposed_slots": [
                {
                    "debut": _dt(22, 14, 30).isoformat(),
                    "fin": _dt(22, 15, 30).isoformat(),
                    "is_primary": True,
                }
            ],
            "assignments": [{"evaluator_id": 50, "critere_ids": ["sql"]}],
        },
    )
    assert res_conflict.status_code == 409


# ---------------------------------------------------------------------------
# Compétences (RG-19)
# ---------------------------------------------------------------------------


def test_rg_19_rejects_evaluator_below_level_4(
    app: FastAPI,
    api_client: TestClient,
    eval_interne_actor: ActorContext,
) -> None:
    app.dependency_overrides[get_current_actor] = lambda: eval_interne_actor

    res = api_client.post(
        "/api/entretiens",
        json={
            "candidature_id": 1001,
            "offre_id": 10,
            "offre_version_id": 1,
            "candidat_id": 701,
            "type": "technique",
            "duree_minutes": 60,
            "modalite": "visio",
            "lieu_ou_lien": "https://meet.doxa.test/x",
            "proposed_slots": [
                {
                    "debut": _dt(22, 10).isoformat(),
                    "fin": _dt(22, 11).isoformat(),
                    "is_primary": True,
                }
            ],
            "assignments": [{"evaluator_id": 52, "critere_ids": ["sql"]}],
        },
    )
    assert res.status_code == 422
    assert "niveau 4" in res.json()["detail"]


# ---------------------------------------------------------------------------
# Option B verrouillée côté Candidat & token email sécurisé (RG-21)
# ---------------------------------------------------------------------------


def test_rg_21_option_b_rejects_free_date_and_supports_proposed_slots_and_token(
    app: FastAPI,
    api_client: TestClient,
    db_session: Session,
    eval_interne_actor: ActorContext,
    sarah_actor: ActorContext,
    notif_spy: FakeNotificationAdapter,
    audit_spy: FakeAuditAdapter,
) -> None:
    app.dependency_overrides[get_current_actor] = lambda: eval_interne_actor
    created = _create_sample_entretien(api_client, candidature_id=1001, candidat_id=701)
    entretien_id = created["id"]
    raw_token = created["slot_token"]
    assert raw_token is not None

    # Vérifier que seul le hash SHA-256 est stocké en base.
    stored_token = db_session.exec(
        select(CandidateSlotToken).where(CandidateSlotToken.entretien_id == entretien_id)
    ).first()
    assert stored_token is not None
    assert stored_token.token_hash == hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    assert stored_token.token_hash != raw_token

    alt_slot = next(slot for slot in created["proposed_slots"] if not slot["is_primary"])

    # 1. Toute tentative de date libre est strictement rejetée (422).
    res_free_date = api_client.post(
        f"/api/entretiens/{entretien_id}/candidat-reponse",
        json={
            "action": "CHOISIR_PLAGE",
            "proposed_slot_id": alt_slot["id"],
            "debut": _dt(25, 9).isoformat(),
            "token": raw_token,
        },
    )
    assert res_free_date.status_code == 422

    # 2. Sans JWT ni token => 401.
    app.dependency_overrides.pop(get_optional_actor, None)
    res_unauth = api_client.post(
        f"/api/entretiens/{entretien_id}/candidat-reponse",
        json={"action": "CONFIRMER"},
    )
    assert res_unauth.status_code == 401

    # 3. Choix d'une plage inexistante => 422.
    app.dependency_overrides[get_optional_actor] = lambda: sarah_actor
    res_bad_slot = api_client.post(
        f"/api/entretiens/{entretien_id}/candidat-reponse",
        json={"action": "CHOISIR_PLAGE", "proposed_slot_id": 999999},
    )
    assert res_bad_slot.status_code == 422

    # 4. Choix valide via token email (usage unique) sans JWT.
    app.dependency_overrides.pop(get_optional_actor, None)
    res_ok = api_client.post(
        f"/api/entretiens/{entretien_id}/candidat-reponse",
        json={
            "action": "CHOISIR_PLAGE",
            "proposed_slot_id": alt_slot["id"],
            "token": raw_token,
        },
    )
    assert res_ok.status_code == 200
    body = res_ok.json()
    assert body["statut"] == StatutEntretien.CONFIRME.value
    assert body["debut"] == alt_slot["debut"]
    slot_statuses = {s["id"]: s["statut"] for s in body["proposed_slots"]}
    assert slot_statuses[alt_slot["id"]] == StatutProposedSlot.ACCEPTE.value
    assert sum(1 for st in slot_statuses.values() if st == StatutProposedSlot.EXPIRE.value) == 2

    # 5. Rejeu du même token => 401 (usage unique).
    res_replay = api_client.post(
        f"/api/entretiens/{entretien_id}/candidat-reponse",
        json={"action": "CONFIRMER", "token": raw_token},
    )
    assert res_replay.status_code == 401

    assert any(n.event_type == "entretien.plage_modifiee" for n in notif_spy.notifications)
    assert any(e.action == "entretien.candidat_choisir_plage" for e in audit_spy.events)


def test_rg_21_option_b_expired_token_and_aucune_plage_report(
    app: FastAPI,
    api_client: TestClient,
    db_session: Session,
    eval_interne_actor: ActorContext,
    sarah_actor: ActorContext,
    cand_spy: FakeCandidatureAdapter,
) -> None:
    app.dependency_overrides[get_current_actor] = lambda: eval_interne_actor
    created = _create_sample_entretien(api_client, candidature_id=1001, candidat_id=701)
    entretien_id = created["id"]

    # Token expiré => 401.
    expired_token = service.issue_candidate_slot_token(
        db_session,
        entretien_id=entretien_id,
        candidat_id=701,
        ttl_hours=-1,
    )
    db_session.commit()
    res_expired = api_client.post(
        f"/api/entretiens/{entretien_id}/candidat-reponse",
        json={"action": "CONFIRMER", "token": expired_token},
    )
    assert res_expired.status_code == 401

    # AUCUNE_PLAGE via JWT candidat => REPORT_A_TRAITER + contraintes mises à jour.
    app.dependency_overrides[get_optional_actor] = lambda: sarah_actor
    res_none = api_client.post(
        f"/api/entretiens/{entretien_id}/candidat-reponse",
        json={"action": "AUCUNE_PLAGE", "commentaire": "Indisponible cette semaine."},
    )
    assert res_none.status_code == 200
    assert res_none.json()["statut"] == StatutEntretien.REPORT_A_TRAITER.value
    assert (1001, "REPORT_A_TRAITER", False) in cand_spy.status_updates

    contraintes = api_client.get("/api/candidatures/1001/contraintes").json()
    assert contraintes["has_report_a_traiter"] is True
    assert len(contraintes["refused_slots"]) == 3


# ---------------------------------------------------------------------------
# Reprogrammation atomique & Désistement d'urgence (cas Mehdi — RG-22)
# ---------------------------------------------------------------------------


def test_rg_22_desistement_mehdi_5_entretiens_and_reprogrammer_revokes_replaced(
    app: FastAPI,
    api_client: TestClient,
    db_session: Session,
    eval_interne_actor: ActorContext,
    mehdi_actor: ActorContext,
    notif_spy: FakeNotificationAdapter,
    audit_spy: FakeAuditAdapter,
) -> None:
    app.dependency_overrides[get_current_actor] = lambda: eval_interne_actor

    # Disponibilité large mardi 9h-18h pour Mehdi.
    api_client.post(
        "/api/disponibilites",
        json={
            "user_id": mehdi_actor.user_id,
            "debut": _dt(22, 9).isoformat(),
            "fin": _dt(22, 18).isoformat(),
            "disponible": True,
        },
    )

    # 5 entretiens mardi après-midi (13h-18h) avec Mehdi.
    created_ids: list[int] = []
    for idx in range(5):
        item = _create_sample_entretien(
            api_client,
            candidature_id=1001 + idx,
            candidat_id=701 + idx,
            evaluator_id=mehdi_actor.user_id,
            day=22,
            hour=13 + idx,
        )
        created_ids.append(item["id"])

    # Désistement d'urgence de Mehdi mardi 13h-18h.
    app.dependency_overrides[get_current_actor] = lambda: mehdi_actor
    res_desist = api_client.post(
        "/api/entretiens/desistement",
        json={
            "debut": _dt(22, 13).isoformat(),
            "fin": _dt(22, 18).isoformat(),
            "motif": "Urgence client majeure",
            "via_ia": True,
        },
    )
    assert res_desist.status_code == 200
    desist_body = res_desist.json()
    assert desist_body["impacted_count"] == 5
    assert [e["id"] for e in desist_body["impacted_entretiens"]] == created_ids

    # La disponibilité 9h-18h a été découpée proprement en [9h-13h disponible, 13h-18h indispo].
    slots = list(
        db_session.exec(
            select(AvailabilitySlot)
            .where(AvailabilitySlot.user_id == mehdi_actor.user_id)
            .order_by(AvailabilitySlot.debut)
        ).all()
    )
    assert len(slots) == 2
    assert slots[0].disponible is True
    assert slots[1].disponible is False

    # Reprogrammation atomique du premier entretien avec le remplaçant (51).
    app.dependency_overrides[get_current_actor] = lambda: eval_interne_actor
    res_reprog = api_client.post(
        f"/api/entretiens/{created_ids[0]}/reprogrammer",
        json={
            "debut": _dt(23, 14).isoformat(),
            "fin": _dt(23, 15).isoformat(),
            "motif": "Remplacement suite au désistement de Mehdi",
            "assignments": [{"evaluator_id": 51, "critere_ids": ["sql", "powerbi"]}],
            "via_ia": True,
        },
    )
    assert res_reprog.status_code == 200
    reprog = res_reprog.json()
    assert reprog["statut"] == StatutEntretien.REPROGRAMME.value

    # Mehdi est immédiatement marqué REVOQUEE (anti-faille accès CV).
    assignments = list(
        db_session.exec(
            select(EvaluationAssignment).where(EvaluationAssignment.entretien_id == created_ids[0])
        ).all()
    )
    statuses = {a.evaluator_id: a.status for a in assignments}
    assert statuses[mehdi_actor.user_id] == StatutEvaluationAssignment.REVOQUEE.value
    assert statuses[51] == StatutEvaluationAssignment.ASSIGNEE.value

    assert any(n.event_type == "entretien.reprogramme" for n in notif_spy.notifications)
    assert any(a.action == "entretien.reprogrammer" and a.via_ia for a in audit_spy.events)


# ---------------------------------------------------------------------------
# Préparation, pagination sans N+1 & RBAC
# ---------------------------------------------------------------------------


def test_preparation_update_and_list_without_n_plus_1(
    app: FastAPI,
    api_client: TestClient,
    db_session: Session,
    eval_interne_actor: ActorContext,
) -> None:
    app.dependency_overrides[get_current_actor] = lambda: eval_interne_actor
    first = _create_sample_entretien(api_client, candidature_id=1001, candidat_id=701, hour=10)
    _create_sample_entretien(api_client, candidature_id=1002, candidat_id=702, hour=14)

    res_prep = api_client.put(
        f"/api/entretiens/{first['id']}/preparation",
        json={
            "consignes_candidat": "Apporter une étude de cas Power BI.",
            "preparations": [
                {
                    "evaluator_id": 50,
                    "questions": [
                        {
                            "categorie": "TECHNIQUE",
                            "question": "Comment avez-vous optimisé vos requêtes SQL bancaires ?",
                            "critere_id": "sql",
                        }
                    ],
                }
            ],
            "via_ia": True,
        },
    )
    assert res_prep.status_code == 200
    assert len(res_prep.json()["assignments"][0]["questions_json"]) == 1

    # Vérifier zéro N+1 : COUNT + SELECT entretiens + SELECT slots + SELECT assignments = 4.
    select_queries: list[str] = []

    def _count_selects(*args: Any) -> None:
        statement = str(args[2]).lstrip()
        if statement.upper().startswith("SELECT"):
            select_queries.append(statement)

    event.listen(db_session.get_bind(), "before_cursor_execute", _count_selects)
    try:
        res_list = api_client.get(
            "/api/entretiens",
            params={"offre_id": 10, "date": "2026-12-22"},
        )
    finally:
        event.remove(db_session.get_bind(), "before_cursor_execute", _count_selects)

    assert res_list.status_code == 200
    assert res_list.json()["total"] == 2
    assert len(select_queries) == 4


def test_rbac_and_fail_closed_401(
    app: FastAPI,
    api_client: TestClient,
    sarah_actor: ActorContext,
    mehdi_actor: ActorContext,
) -> None:
    app.dependency_overrides.pop(get_current_actor, None)
    assert api_client.get("/api/entretiens").status_code == 401
    assert api_client.get("/api/disponibilites").status_code == 401

    app.dependency_overrides[get_current_actor] = lambda: sarah_actor
    assert api_client.get("/api/entretiens").status_code == 403
    assert api_client.get("/api/candidatures/1001/contraintes").status_code == 403

    app.dependency_overrides[get_current_actor] = lambda: mehdi_actor
    assert (
        api_client.post(
            "/api/entretiens",
            json={
                "candidature_id": 1001,
                "offre_version_id": 1,
                "type": "rh",
                "duree_minutes": 30,
                "modalite": "visio",
                "lieu_ou_lien": "https://meet.doxa.test/r",
                "proposed_slots": [
                    {
                        "debut": _dt(22, 10).isoformat(),
                        "fin": _dt(22, 10, 30).isoformat(),
                        "is_primary": True,
                    }
                ],
                "assignments": [{"evaluator_id": 50}],
            },
        ).status_code
        == 403
    )
