"""Routes HTTP en lecture seule du module audit (aucune route PUT/PATCH/DELETE)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from recrutement_api.core.db import SessionDep
from recrutement_api.modules.audit import service
from recrutement_api.modules.audit.errors import AuditError
from recrutement_api.modules.audit.ports import (
    AuditActor,
    AuditScopePort,
    get_default_scope_port,
)
from recrutement_api.modules.audit.schemas import (
    AuditTimelineFilters,
    AuditTimelineResponse,
    TimelineSortOrder,
)

router = APIRouter(prefix="/audit", tags=["audit"])


def get_current_actor() -> AuditActor:
    """Dépendance d'authentification fail-closed tant que BE-01 (`auth`) n'est pas câblé."""
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentification requise.",
    )


def get_audit_scope_port() -> AuditScopePort:
    """Dépendance injectable de résolution du périmètre Manager / Recruteur."""
    return get_default_scope_port()


ActorDep = Annotated[AuditActor, Depends(get_current_actor)]
ScopePortDep = Annotated[AuditScopePort, Depends(get_audit_scope_port)]


def _raise_http(exc: AuditError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={
            "error": exc.message,
            "code": exc.code,
            "champ": exc.field,
        },
    )


@router.get(
    "/timeline",
    response_model=AuditTimelineResponse,
    summary="Timeline chronologique immuable du journal d'audit (paginée, filtrée par RBAC)",
)
def read_audit_timeline(
    session: SessionDep,
    actor: ActorDep,
    scope_port: ScopePortDep,
    demande_id: Annotated[int | None, Query(ge=1)] = None,
    offre_id: Annotated[int | None, Query(ge=1)] = None,
    entity_type: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    actor_role: Annotated[str | None, Query(min_length=1, max_length=32)] = None,
    action: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
    via_ia: Annotated[bool | None, Query()] = None,
    order: Annotated[TimelineSortOrder, Query()] = TimelineSortOrder.ASC,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditTimelineResponse:
    filters = AuditTimelineFilters(
        demande_id=demande_id,
        offre_id=offre_id,
        entity_type=entity_type,
        actor_role=actor_role,
        action=action,
        via_ia=via_ia,
        order=order,
        limit=limit,
        offset=offset,
    )
    try:
        return service.list_audit_timeline(
            session,
            actor=actor,
            scope_port=scope_port,
            filters=filters,
        )
    except AuditError as exc:
        raise _raise_http(exc) from exc
