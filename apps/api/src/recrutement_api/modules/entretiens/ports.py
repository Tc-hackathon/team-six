"""Ports d'intégration découplés vers auth, audit, compétences, candidatures et notifications.

Tant que BE-01 (#2), BE-02 (#3), BE-06 (#7) et le module notifications SMTP ne
sont pas fusionnés sur `main`, `entretiens` dépend uniquement de ces contrats typés.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from fastapi import HTTPException, status
from sqlmodel import Session

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ActorContext:
    """Identité minimale de l'utilisateur authentifié (alignée sur BE-01 #2)."""

    user_id: int
    role: str
    email: str | None = None
    candidat_id: int | None = None


@dataclass(frozen=True, slots=True)
class CandidatureRef:
    """Référence minimale d'une candidature renvoyée par le module BE-06 (#7)."""

    id: int
    candidat_id: int
    offre_id: int
    statut: str


class AuditPort(Protocol):
    """Contrat minimal compatible avec `audit.service.record_audit_event` (BE-02 #3)."""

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
    ) -> None: ...


class CompetencePort(Protocol):
    """Contrat de vérification des niveaux de compétence d'un évaluateur (BE-01 #2)."""

    def get_evaluator_levels(
        self,
        session: Session,
        *,
        evaluator_id: int,
        critere_ids: Sequence[str],
    ) -> Mapping[str, int] | None:
        """Retourne `{critere_id: niveau}` (1..5), ou `None` si le fournisseur n'est pas branché."""
        ...


class CandidaturePort(Protocol):
    """Contrat minimal de synchronisation de statut vers BE-06 (#7)."""

    def get_candidature(
        self,
        session: Session,
        candidature_id: int,
    ) -> CandidatureRef | None: ...

    def update_statut(
        self,
        session: Session,
        *,
        candidature_id: int,
        new_statut: str,
        actor: ActorContext,
        via_ia: bool = False,
        motif: str | None = None,
    ) -> None: ...


class NotificationPort(Protocol):
    """Contrat minimal d'envoi d'emails transactionnels (Mailpit / SMTP)."""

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
    ) -> None: ...


class LoggingAuditAdapter:
    """Adaptateur transitoire tant que `audit_logs` (BE-02 #3) n'est pas fusionné."""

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
        logger.info(
            "audit_event action=%s entity=%s:%s actor=%s(%s) %s->%s offre_id=%s via_ia=%s motif=%s",
            action,
            entity_type,
            entity_id,
            actor.user_id,
            actor.role,
            old_status,
            new_status,
            offre_id,
            via_ia,
            motif,
            extra={"audit_metadata": dict(metadata) if metadata else {}},
        )


class UnwiredCompetenceAdapter:
    """Fournisseur transitoire tant que `user_competences` (BE-01 #2) n'est pas fusionné."""

    def get_evaluator_levels(
        self,
        session: Session,
        *,
        evaluator_id: int,
        critere_ids: Sequence[str],
    ) -> Mapping[str, int] | None:
        return None


class NoopCandidatureAdapter:
    """Adaptateur transitoire tant que BE-06 (#7) n'est pas fusionné."""

    def get_candidature(
        self,
        session: Session,
        candidature_id: int,
    ) -> CandidatureRef | None:
        return None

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
        logger.info(
            "candidature_status_sync_pending candidature_id=%s new_statut=%s via_ia=%s",
            candidature_id,
            new_statut,
            via_ia,
        )


class LoggingNotificationAdapter:
    """Adaptateur transitoire tant que le module SMTP/Mailpit n'est pas fusionné."""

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
        # Ne jamais journaliser le token brut en clair dans les logs.
        logger.info(
            "notification_event type=%s entretien_id=%s candidature_id=%s "
            "old=(%s,%s) new=(%s,%s) has_token=%s evaluators=%s",
            event_type,
            entretien_id,
            candidature_id,
            old_debut,
            old_fin,
            new_debut,
            new_fin,
            slot_token is not None,
            list(evaluator_ids),
            extra={"notification_metadata": dict(metadata) if metadata else {}},
        )


def get_current_actor() -> ActorContext:
    """Authentification fermée par défaut (à remplacer par BE-01 `get_current_user`)."""
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentification requise.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_optional_actor() -> ActorContext | None:
    """Permet les routes accessibles par JWT OU par lien email signé (ex. Option B)."""
    return None


def get_audit_port() -> AuditPort:
    return LoggingAuditAdapter()


def get_competence_port() -> CompetencePort:
    return UnwiredCompetenceAdapter()


def get_candidature_port() -> CandidaturePort:
    return NoopCandidatureAdapter()


def get_notification_port() -> NotificationPort:
    return LoggingNotificationAdapter()
