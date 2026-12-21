"""Schémas Pydantic (contrats d'entrée et de sortie) du module organisation."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from recrutement_api.modules.auth import UserRole
from recrutement_api.modules.organisation.models import CriteriaCategory


class CriteriaCatalogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    department_id: int
    libelle: str
    categorie_defaut: CriteriaCategory
    description: str | None
    created_at: datetime


class DepartmentRead(BaseModel):
    id: int
    nom: str
    criteres_defaut: list[dict[str, Any]]
    langues_defaut: list[str]
    created_at: datetime


class DepartmentDetailRead(DepartmentRead):
    criteria_catalog: list[CriteriaCatalogRead]


class DepartmentListRead(BaseModel):
    items: list[DepartmentRead]
    total: int
    limit: int
    offset: int


class UserCompetenceRead(BaseModel):
    competence_id: int
    libelle: str
    categorie: str | None
    niveau: int


class EvaluatorRead(BaseModel):
    id: int
    email: str
    nom: str
    prenom: str
    role: UserRole
    department_id: int | None
    competences: list[UserCompetenceRead]


class EvaluatorListRead(BaseModel):
    items: list[EvaluatorRead]
    total: int
    limit: int
    offset: int


class PerimetreRead(BaseModel):
    """Résumé du périmètre et des droits d'un utilisateur pour le Frontend et l'IA."""

    user_id: int
    email: str
    nom: str
    prenom: str
    role: UserRole
    department_id: int | None
    department_nom: str | None
    is_internal: bool
    can_use_assistant: bool
    eligible_evaluateur: bool
    allowed_actions: list[str]
    competences: list[UserCompetenceRead]
