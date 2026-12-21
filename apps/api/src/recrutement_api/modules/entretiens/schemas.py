"""Contrats d'entrée et de sortie Pydantic du module entretiens (Option B verrouillée)."""

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from recrutement_api.modules.entretiens.models import (
    ModaliteEntretien,
    StatutEntretien,
    StatutEvaluationAssignment,
    StatutProposedSlot,
    TypeEntretien,
)


class AvailabilitySlotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int = Field(gt=0)
    debut: datetime
    fin: datetime
    disponible: bool = True

    @model_validator(mode="after")
    def _validate_interval(self) -> "AvailabilitySlotCreate":
        if self.fin <= self.debut:
            msg = "L'heure de fin doit être postérieure à l'heure de début."
            raise ValueError(msg)
        return self


class AvailabilitySlotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    debut: datetime
    fin: datetime
    disponible: bool


class ProposedSlotInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    debut: datetime
    fin: datetime
    is_primary: bool = False

    @model_validator(mode="after")
    def _validate_interval(self) -> "ProposedSlotInput":
        if self.fin <= self.debut:
            msg = "La fin de la plage proposée doit être postérieure au début."
            raise ValueError(msg)
        return self


class ProposedSlotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    entretien_id: int
    debut: datetime
    fin: datetime
    statut: StatutProposedSlot
    is_primary: bool


class AssignmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluator_id: int = Field(gt=0)
    critere_ids: list[str] = Field(default_factory=list, max_length=50)


class EvaluationAssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    entretien_id: int
    evaluator_id: int
    critere_ids: list[str]
    questions_json: list[dict[str, Any]]
    status: StatutEvaluationAssignment


class EntretienCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidature_id: int = Field(gt=0)
    offre_id: int | None = Field(default=None, gt=0)
    offre_version_id: int = Field(gt=0)
    candidat_id: int | None = Field(default=None, gt=0)
    type: TypeEntretien
    duree_minutes: int = Field(gt=0, le=480)
    modalite: ModaliteEntretien
    lieu_ou_lien: str = Field(min_length=2, max_length=500)
    consignes_candidat: str | None = Field(default=None, max_length=3000)
    proposed_slots: list[ProposedSlotInput] = Field(min_length=1, max_length=4)
    assignments: list[AssignmentInput] = Field(min_length=1, max_length=10)
    issue_slot_token: bool = True
    via_ia: bool = False

    @field_validator("lieu_ou_lien")
    @classmethod
    def _strip_lieu(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 2:
            msg = "Le lieu ou lien d'entretien est requis."
            raise ValueError(msg)
        return stripped

    @model_validator(mode="after")
    def _validate_slots_and_assignments(self) -> "EntretienCreate":
        primary_count = sum(1 for slot in self.proposed_slots if slot.is_primary)
        if primary_count > 1:
            msg = "Une seule plage peut être marquée principale (`is_primary=true`)."
            raise ValueError(msg)
        evaluator_ids = [item.evaluator_id for item in self.assignments]
        if len(set(evaluator_ids)) != len(evaluator_ids):
            msg = "Un même évaluateur ne peut pas être assigné deux fois au même entretien."
            raise ValueError(msg)
        return self


class EntretienRead(BaseModel):
    id: int
    candidature_id: int
    offre_id: int | None = None
    offre_version_id: int
    type: TypeEntretien
    duree_minutes: int
    modalite: ModaliteEntretien
    lieu_ou_lien: str
    debut: datetime
    fin: datetime
    statut: StatutEntretien
    consignes_candidat: str | None = None
    organise_par: int
    created_at: datetime
    proposed_slots: list[ProposedSlotRead]
    assignments: list[EvaluationAssignmentRead]


class EntretienPageRead(BaseModel):
    items: list[EntretienRead]
    total: int
    page: int
    page_size: int
    total_pages: int


class EntretienCreateRead(EntretienRead):
    # Retourné une seule fois à la création pour composer le lien email sécurisé (Option B).
    slot_token: str | None = None


class PreparationQuestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    categorie: Literal["TECHNIQUE", "RAISONNEMENT", "MISE_EN_SITUATION", "COMPORTEMENTAL"] = (
        "TECHNIQUE"
    )
    question: str = Field(min_length=5, max_length=1000)
    critere_id: str | None = Field(default=None, max_length=64)
    extrait_source: str | None = Field(default=None, max_length=1000)


class AssignmentPreparationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluator_id: int = Field(gt=0)
    questions: list[PreparationQuestionInput] = Field(min_length=1, max_length=30)


class EntretienPreparationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consignes_candidat: str | None = Field(default=None, max_length=3000)
    preparations: list[AssignmentPreparationInput] = Field(min_length=1, max_length=10)
    via_ia: bool = False


class CandidatReponseAction(StrEnum):
    CONFIRMER = "CONFIRMER"
    CHOISIR_PLAGE = "CHOISIR_PLAGE"
    AUCUNE_PLAGE = "AUCUNE_PLAGE"


class CandidatReponseRequest(BaseModel):
    """Contrat strict Option B : zéro saisie libre de date/heure autorisée (`extra='forbid'`)."""

    model_config = ConfigDict(extra="forbid")

    action: CandidatReponseAction
    proposed_slot_id: int | None = Field(default=None, gt=0)
    token: str | None = Field(default=None, min_length=16, max_length=256)
    commentaire: str | None = Field(default=None, max_length=1000)

    @field_validator("commentaire")
    @classmethod
    def _strip_commentaire(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @model_validator(mode="after")
    def _validate_action_fields(self) -> "CandidatReponseRequest":
        if self.action == CandidatReponseAction.CHOISIR_PLAGE and self.proposed_slot_id is None:
            msg = "`proposed_slot_id` est obligatoire pour l'action CHOISIR_PLAGE."
            raise ValueError(msg)
        if self.action != CandidatReponseAction.CHOISIR_PLAGE and self.proposed_slot_id is not None:
            msg = "`proposed_slot_id` n'est autorisé que pour l'action CHOISIR_PLAGE."
            raise ValueError(msg)
        return self


class EntretienReprogrammerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    debut: datetime
    fin: datetime
    motif: str = Field(min_length=3, max_length=500)
    modalite: ModaliteEntretien | None = None
    lieu_ou_lien: str | None = Field(default=None, min_length=2, max_length=500)
    alternative_slots: list[ProposedSlotInput] = Field(default_factory=list, max_length=3)
    assignments: list[AssignmentInput] | None = Field(default=None, min_length=1, max_length=10)
    via_ia: bool = False

    @field_validator("motif")
    @classmethod
    def _strip_motif(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            msg = "Le motif de reprogrammation doit contenir au moins 3 caractères."
            raise ValueError(msg)
        return stripped

    @model_validator(mode="after")
    def _validate_interval(self) -> "EntretienReprogrammerRequest":
        if self.fin <= self.debut:
            msg = "L'heure de fin doit être postérieure à l'heure de début."
            raise ValueError(msg)
        if self.assignments is not None:
            ids = [item.evaluator_id for item in self.assignments]
            if len(set(ids)) != len(ids):
                msg = "Un même évaluateur ne peut pas être assigné deux fois au même entretien."
                raise ValueError(msg)
        return self


class DesistementRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluator_id: int | None = Field(default=None, gt=0)
    debut: datetime
    fin: datetime
    motif: str = Field(min_length=3, max_length=500)
    via_ia: bool = False

    @field_validator("motif")
    @classmethod
    def _strip_motif(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            msg = "Le motif de désistement doit contenir au moins 3 caractères."
            raise ValueError(msg)
        return stripped

    @model_validator(mode="after")
    def _validate_interval(self) -> "DesistementRequest":
        if self.fin <= self.debut:
            msg = "La fin de l'indisponibilité doit être postérieure au début."
            raise ValueError(msg)
        return self


class DesistementResultRead(BaseModel):
    evaluator_id: int
    debut: datetime
    fin: datetime
    motif: str
    impacted_entretiens: list[EntretienRead]
    impacted_count: int


class CandidatureContraintesRead(BaseModel):
    candidature_id: int
    entretiens_statuts: dict[int, StatutEntretien]
    accepted_slots: list[ProposedSlotRead]
    refused_slots: list[ProposedSlotRead]
    has_report_a_traiter: bool
    total_entretiens: int
