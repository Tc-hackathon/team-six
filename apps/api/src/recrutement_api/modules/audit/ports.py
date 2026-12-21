"""Ports (DIP) isolant `audit` des modules `auth`, `demandes` et `offres`.

Tant que BE-01 (#2), BE-03 (#4) et BE-04 (#5) ne sont pas fusionnés sur `main` :
- `get_current_actor` échoue fermé (HTTP 401).
- `AuditScopePort` permet de résoudre le périmètre d'un Manager (ses demandes)
  ou d'un Recruteur (ses offres) sans importer les modèles d'autres modules.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from sqlmodel import Session

from recrutement_api.modules.audit.errors import AuditDependencyNotConfiguredError


class ActorLike(Protocol):
    """Tout contexte acteur exposant `user_id` et `role` (ex. `candidatures.ports.ActorContext`)."""

    @property
    def user_id(self) -> int: ...

    @property
    def role(self) -> str: ...


@dataclass(frozen=True, slots=True)
class AuditActor:
    """Identité vérifiée côté serveur pour les appels `audit`."""

    user_id: int
    role: str
    email: str | None = None


class AuditScopePort(Protocol):
    """Contrat de résolution du périmètre ABAC pour Manager et Recruteur."""

    def list_manager_demande_ids(self, session: Session, manager_id: int) -> Sequence[int]: ...

    def list_recruteur_offre_ids(self, session: Session, recruteur_id: int) -> Sequence[int]: ...


class UnconfiguredAuditScopePort:
    """Implémentation fail-closed tant que BE-03 (#4) et BE-04 (#5) ne sont pas câblés."""

    def list_manager_demande_ids(self, session: Session, manager_id: int) -> Sequence[int]:
        raise AuditDependencyNotConfiguredError("demandes.scope")

    def list_recruteur_offre_ids(self, session: Session, recruteur_id: int) -> Sequence[int]:
        raise AuditDependencyNotConfiguredError("offres.scope")


def get_default_scope_port() -> AuditScopePort:
    return UnconfiguredAuditScopePort()
