"""Ports (DIP) isolant `decisions` des modules externes pas encore fusionnés.

Aucun import de `models.py` d'un autre module n'est effectué (cf. CONTRIBUTING.md).
Dès le merge de BE-01 (#2), BE-02 (#3), BE-04 (#5) et BE-09 (#10), il suffit de
fournir les implémentations concrètes dans les dépendances FastAPI correspondantes.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol

from sqlmodel import Session

from recrutement_api.modules.decisions.errors import DecisionDependencyNotConfiguredError


@dataclass(frozen=True, slots=True)
class AuthenticatedActor:
    """Identité vérifiée côté serveur (issues de BE-01 `get_current_user`)."""

    user_id: int
    role: str
    department_id: int | None = None
    email: str | None = None


@dataclass(frozen=True, slots=True)
class OfferSnapshot:
    id: int
    titre: str
    nb_postes: int
    statut: str
    demande_id: int | None = None
    manager_id: int | None = None
    recruteur_id: int | None = None


@dataclass(frozen=True, slots=True)
class CandidateSnapshot:
    id: int
    email: str
    nom_complet: str
    statut: str


@dataclass(frozen=True, slots=True)
class CriterionNoteSnapshot:
    critere_id: int
    critere_libelle: str
    poids: Decimal
    categorie: str
    note: int
    observation: str


@dataclass(frozen=True, slots=True)
class EvaluationSnapshot:
    evaluation_id: int
    entretien_id: int
    candidature_id: int
    candidat_nom: str
    evaluator_id: int
    grille_version_id: int
    grille_version_numero: int
    statut: str
    recommandation: str
    appreciation_generale: str
    notes: tuple[CriterionNoteSnapshot, ...]


@dataclass(frozen=True, slots=True)
class RealizedInterviewSnapshot:
    entretien_id: int
    candidature_id: int
    evaluateur_id: int
    has_submitted_evaluation: bool


@dataclass(frozen=True, slots=True)
class AuditEntryPayload:
    demande_id: int | None
    offre_id: int
    entity_type: str
    entity_id: int
    action: str
    actor_id: int
    actor_role: str
    old_status: str | None
    new_status: str | None
    decision_mode: str | None
    motif: str | None
    fiche_version_id: int | None
    via_ia: bool
    metadata_json: dict[str, Any]


@dataclass(frozen=True, slots=True)
class DecisionNotificationPayload:
    offre_id: int
    offre_titre: str
    candidature_id: int
    candidat_email: str
    candidat_nom: str
    statut_final: str
    idempotency_key: str


class OfferPort(Protocol):
    """Contrat vers `offres` (BE-04 #5) et `candidatures` (BE-06 #7 / BE-07 #8)."""

    def get_offer(self, session: Session, offre_id: int) -> OfferSnapshot | None: ...

    def update_status(self, session: Session, offre_id: int, new_status: str) -> None: ...

    def list_candidates(self, session: Session, offre_id: int) -> Sequence[CandidateSnapshot]: ...

    def update_candidate_statuses(
        self,
        session: Session,
        offre_id: int,
        retained_ids: Sequence[int],
        rejected_ids: Sequence[int],
    ) -> None: ...

    def revoke_evaluator_accesses(
        self,
        session: Session,
        offre_id: int,
        revoked_at: datetime,
    ) -> int: ...


class EvaluationsPort(Protocol):
    """Contrat vers `evaluations.service` (BE-09 #10) et `entretiens` (BE-08 #9)."""

    def list_submitted_evaluations(
        self, session: Session, offre_id: int
    ) -> Sequence[EvaluationSnapshot]: ...

    def list_realized_interviews(
        self, session: Session, offre_id: int
    ) -> Sequence[RealizedInterviewSnapshot]: ...


class AuditPort(Protocol):
    """Contrat vers `audit.service.record_audit_log` (BE-02 #3)."""

    def record(self, session: Session, entry: AuditEntryPayload) -> None: ...


class NotificationsPort(Protocol):
    """Contrat vers `notifications.service` (BE-09 #10)."""

    def notify_candidate_decision(
        self, session: Session, payload: DecisionNotificationPayload
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class DecisionPorts:
    """Regroupe les ports externes injectés dans le service."""

    offers: OfferPort
    evaluations: EvaluationsPort
    audit: AuditPort
    notifications: NotificationsPort


class UnconfiguredOfferPort:
    def get_offer(self, session: Session, offre_id: int) -> OfferSnapshot | None:
        raise DecisionDependencyNotConfiguredError("offres")

    def update_status(self, session: Session, offre_id: int, new_status: str) -> None:
        raise DecisionDependencyNotConfiguredError("offres")

    def list_candidates(self, session: Session, offre_id: int) -> Sequence[CandidateSnapshot]:
        raise DecisionDependencyNotConfiguredError("candidatures")

    def update_candidate_statuses(
        self,
        session: Session,
        offre_id: int,
        retained_ids: Sequence[int],
        rejected_ids: Sequence[int],
    ) -> None:
        raise DecisionDependencyNotConfiguredError("candidatures")

    def revoke_evaluator_accesses(
        self, session: Session, offre_id: int, revoked_at: datetime
    ) -> int:
        raise DecisionDependencyNotConfiguredError("documents.access_revocation")


class UnconfiguredEvaluationsPort:
    def list_submitted_evaluations(
        self, session: Session, offre_id: int
    ) -> Sequence[EvaluationSnapshot]:
        raise DecisionDependencyNotConfiguredError("evaluations")

    def list_realized_interviews(
        self, session: Session, offre_id: int
    ) -> Sequence[RealizedInterviewSnapshot]:
        raise DecisionDependencyNotConfiguredError("entretiens")


class UnconfiguredAuditPort:
    def record(self, session: Session, entry: AuditEntryPayload) -> None:
        raise DecisionDependencyNotConfiguredError("audit")


class UnconfiguredNotificationsPort:
    def notify_candidate_decision(
        self, session: Session, payload: DecisionNotificationPayload
    ) -> None:
        raise DecisionDependencyNotConfiguredError("notifications")


def get_default_ports() -> DecisionPorts:
    """Implémentation fail-closed par défaut tant que les modules partenaires sont en attente."""
    return DecisionPorts(
        offers=UnconfiguredOfferPort(),
        evaluations=UnconfiguredEvaluationsPort(),
        audit=UnconfiguredAuditPort(),
        notifications=UnconfiguredNotificationsPort(),
    )
