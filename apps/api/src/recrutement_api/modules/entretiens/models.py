"""Tables SQLModel du module entretiens (Étape 7, RG-19 à RG-22).

Les clés étrangères vers les modules externes (`users`, `candidatures`,
`candidats`, `offres`, `offre_versions`) restent des colonnes entières indexées
sans contrainte FK SQL dure tant que BE-01 (#2), BE-04 (#5) et BE-06 (#7) ne
sont pas fusionnées sur `main`.
"""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _sql_in_list(enum_cls: type[StrEnum]) -> str:
    return ", ".join(f"'{member.value}'" for member in enum_cls)


class TypeEntretien(StrEnum):
    RH = "rh"
    TECHNIQUE = "technique"
    MANAGER = "manager"
    TEST = "test"
    MISE_EN_SITUATION = "mise_en_situation"


class ModaliteEntretien(StrEnum):
    PRESENTIEL = "presentiel"
    VISIO = "visio"


class StatutEntretien(StrEnum):
    PROPOSE = "PROPOSE"
    CONFIRME = "CONFIRME"
    REPORT_A_TRAITER = "REPORT_A_TRAITER"
    REPROGRAMME = "REPROGRAMME"
    REALISE = "REALISE"
    ANNULE = "ANNULE"


class StatutProposedSlot(StrEnum):
    PROPOSE = "PROPOSE"
    ACCEPTE = "ACCEPTE"
    REFUSE = "REFUSE"
    EXPIRE = "EXPIRE"


class StatutEvaluationAssignment(StrEnum):
    ASSIGNEE = "ASSIGNEE"
    EN_COURS = "EN_COURS"
    SOUMISE = "SOUMISE"
    REVOQUEE = "REVOQUEE"


class AvailabilitySlot(SQLModel, table=True):
    __tablename__ = "availability_slots"
    __table_args__ = (
        CheckConstraint("fin > debut", name="ck_availability_slots_interval"),
        Index("ix_availability_slots_user_interval", "user_id", "debut", "fin"),
    )

    id: int | None = Field(default=None, primary_key=True)
    # Lien futur vers `users.id` (BE-01 #2).
    user_id: int = Field(sa_column=Column(Integer, nullable=False, index=True))
    debut: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    fin: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    disponible: bool = Field(
        default=True,
        sa_column=Column(Boolean, nullable=False, server_default=text("true")),
    )


class Entretien(SQLModel, table=True):
    __tablename__ = "entretiens"
    __table_args__ = (
        CheckConstraint("fin > debut", name="ck_entretiens_interval"),
        CheckConstraint("duree_minutes > 0", name="ck_entretiens_duree_positive"),
        CheckConstraint(
            f"type IN ({_sql_in_list(TypeEntretien)})",
            name="ck_entretiens_type",
        ),
        CheckConstraint(
            f"modalite IN ({_sql_in_list(ModaliteEntretien)})",
            name="ck_entretiens_modalite",
        ),
        CheckConstraint(
            f"statut IN ({_sql_in_list(StatutEntretien)})",
            name="ck_entretiens_statut",
        ),
        Index("ix_entretiens_offre_statut", "offre_id", "statut"),
        Index("ix_entretiens_debut_statut", "debut", "statut"),
    )

    id: int | None = Field(default=None, primary_key=True)
    # Liens futurs vers `candidatures.id` (BE-06), `offres.id` / `offre_versions.id` (BE-04).
    candidature_id: int = Field(sa_column=Column(Integer, nullable=False, index=True))
    offre_id: int | None = Field(default=None, sa_column=Column(Integer, nullable=True, index=True))
    offre_version_id: int = Field(sa_column=Column(Integer, nullable=False, index=True))
    type: str = Field(sa_column=Column(String(32), nullable=False))
    duree_minutes: int = Field(sa_column=Column(Integer, nullable=False))
    modalite: str = Field(sa_column=Column(String(16), nullable=False))
    lieu_ou_lien: str = Field(sa_column=Column(String(500), nullable=False))
    debut: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False, index=True))
    fin: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    statut: str = Field(
        default=StatutEntretien.PROPOSE.value,
        sa_column=Column(
            String(32),
            nullable=False,
            server_default=text(f"'{StatutEntretien.PROPOSE.value}'"),
            index=True,
        ),
    )
    consignes_candidat: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    # Lien futur vers `users.id` (BE-01 #2).
    organise_par: int = Field(sa_column=Column(Integer, nullable=False, index=True))
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(
            DateTime(timezone=True),
            nullable=False,
            server_default=text("now()"),
        ),
    )


class ProposedSlot(SQLModel, table=True):
    __tablename__ = "proposed_slots"
    __table_args__ = (
        CheckConstraint("fin > debut", name="ck_proposed_slots_interval"),
        CheckConstraint(
            f"statut IN ({_sql_in_list(StatutProposedSlot)})",
            name="ck_proposed_slots_statut",
        ),
        Index("ix_proposed_slots_entretien_statut", "entretien_id", "statut"),
    )

    id: int | None = Field(default=None, primary_key=True)
    entretien_id: int = Field(
        sa_column=Column(
            Integer,
            ForeignKey("entretiens.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
    )
    debut: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    fin: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    statut: str = Field(
        default=StatutProposedSlot.PROPOSE.value,
        sa_column=Column(
            String(16),
            nullable=False,
            server_default=text(f"'{StatutProposedSlot.PROPOSE.value}'"),
        ),
    )
    is_primary: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, server_default=text("false")),
    )


class EvaluationAssignment(SQLModel, table=True):
    __tablename__ = "evaluation_assignments"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({_sql_in_list(StatutEvaluationAssignment)})",
            name="ck_evaluation_assignments_status",
        ),
        Index("ix_evaluation_assignments_evaluator_status", "evaluator_id", "status"),
    )

    id: int | None = Field(default=None, primary_key=True)
    entretien_id: int = Field(
        sa_column=Column(
            Integer,
            ForeignKey("entretiens.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
    )
    # Lien futur vers `users.id` (BE-01 #2).
    evaluator_id: int = Field(sa_column=Column(Integer, nullable=False, index=True))
    critere_ids: list[str] = Field(
        default_factory=list,
        sa_column=Column(
            JSON().with_variant(JSONB(), "postgresql"),
            nullable=False,
            server_default=text("'[]'"),
        ),
    )
    questions_json: list[dict[str, Any]] = Field(
        default_factory=list,
        sa_column=Column(
            JSON().with_variant(JSONB(), "postgresql"),
            nullable=False,
            server_default=text("'[]'"),
        ),
    )
    status: str = Field(
        default=StatutEvaluationAssignment.ASSIGNEE.value,
        sa_column=Column(
            String(16),
            nullable=False,
            server_default=text(f"'{StatutEvaluationAssignment.ASSIGNEE.value}'"),
        ),
    )


class CandidateSlotToken(SQLModel, table=True):
    __tablename__ = "candidate_slot_tokens"

    id: int | None = Field(default=None, primary_key=True)
    entretien_id: int = Field(
        sa_column=Column(
            Integer,
            ForeignKey("entretiens.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
    )
    # Lien futur vers `candidats.id` (BE-06 #7).
    candidat_id: int = Field(sa_column=Column(Integer, nullable=False, index=True))
    token_hash: str = Field(
        sa_column=Column(String(64), nullable=False, unique=True, index=True),
    )
    expires_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    used_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
