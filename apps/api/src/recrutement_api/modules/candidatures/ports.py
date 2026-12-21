"""Ports d'intégration découplés vers les modules auth, audit et offres.

Tant que BE-01 (#2), BE-02 (#3) et BE-04 (#5) ne sont pas fusionnés sur `main`,
le module `candidatures` dépend uniquement de ces contrats typés :
- `get_current_actor` échoue fermé (HTTP 401) par défaut, sans aucun contournement.
- `AuditPort` journalise proprement en log structuré jusqu'au branchement de `audit_logs`.
- `CriteriaProviderPort` expose la récupération des critères actifs d'une `fiche_version`.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from fastapi import HTTPException, status
from sqlmodel import Session

from recrutement_api.modules.candidatures.models import CategorieCritere

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ActorContext:
    """Identité minimale de l'utilisateur authentifié (alignée sur BE-01 #2)."""

    user_id: int
    role: str
    email: str | None = None
    candidat_id: int | None = None


@dataclass(frozen=True, slots=True)
class CriteriumDefinition:
    """Définition d'un critère pondéré issu de la `fiche_version` active."""

    id: str | int
    libelle: str
    categorie: CategorieCritere
    poids: Decimal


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


class CriteriaProviderPort(Protocol):
    """Contrat de lecture des critères actifs d'une offre (BE-04 #5)."""

    def get_active_criteria(
        self,
        session: Session,
        offre_id: int,
    ) -> Sequence[CriteriumDefinition]: ...


class LoggingAuditAdapter:
    """Adaptateur transitoire tant que la table `audit_logs` (BE-02 #3) n'existe pas."""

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


class EmptyCriteriaProvider:
    """Fournisseur par défaut tant que `offres` / `fiche_versions` ne sont pas fusionnés."""

    def get_active_criteria(
        self,
        session: Session,
        offre_id: int,
    ) -> Sequence[CriteriumDefinition]:
        return ()


def get_current_actor() -> ActorContext:
    """Authentification fermée par défaut (à remplacer par BE-01 `get_current_user`)."""
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentification requise.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_audit_port() -> AuditPort:
    """Dépendance du port d'audit (à remplacer par BE-02 `record_audit_event`)."""
    return LoggingAuditAdapter()


def get_criteria_provider() -> CriteriaProviderPort:
    """Dépendance du fournisseur de critères (à remplacer par BE-04 #5)."""
    return EmptyCriteriaProvider()
