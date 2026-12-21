"""Schémas Pydantic (contrats d'entrée et de sortie) du module auth."""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from recrutement_api.modules.auth.demo_personas import DemoPersonaKey
from recrutement_api.modules.auth.models import UserRole

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _check_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise ValueError("Adresse email invalide.")
    return cleaned


class AuthenticatedUser(BaseModel):
    """Identité vérifiée injectée dans les routes protégées (jamais `password_hash`)."""

    model_config = ConfigDict(frozen=True)

    id: int
    email: str
    nom: str
    prenom: str
    role: UserRole
    department_id: int | None
    actif: bool


class UserSummary(BaseModel):
    """Projection légère exposée aux autres modules (ex. `organisation`)."""

    model_config = ConfigDict(frozen=True)

    id: int
    email: str
    nom: str
    prenom: str
    role: UserRole
    department_id: int | None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    nom: str
    prenom: str
    role: UserRole
    department_id: int | None
    actif: bool
    created_at: datetime


class LoginRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        return _check_email(value)


class DemoPersonaRead(BaseModel):
    key: DemoPersonaKey
    email: str
    role: UserRole
    label: str


class DemoLoginRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    persona: DemoPersonaKey | None = None
    email: str | None = Field(default=None, min_length=3, max_length=320)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str | None) -> str | None:
        return _check_email(value) if value is not None else None

    @model_validator(mode="after")
    def _require_one_selector(self) -> "DemoLoginRequest":
        if (self.persona is None) == (self.email is None):
            raise ValueError("Renseignez exactement l'un des champs 'persona' ou 'email'.")
        return self


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 — schéma OAuth2, pas un secret.
    expires_in: int
    user: UserRead
