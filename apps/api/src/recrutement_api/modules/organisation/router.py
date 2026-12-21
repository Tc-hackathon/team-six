"""Routes HTTP du module organisation et endpoint transverse `/api/me/perimetre`."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from recrutement_api.core.db import SessionDep
from recrutement_api.modules.auth import (
    INTERNAL_ROLES,
    AuthenticatedUser,
    CurrentUserDep,
    UserRole,
    require_roles,
)
from recrutement_api.modules.organisation import service
from recrutement_api.modules.organisation.schemas import (
    DepartmentDetailRead,
    DepartmentListRead,
    EvaluatorListRead,
    PerimetreRead,
)

router = APIRouter(prefix="/organisation", tags=["organisation"])
me_router = APIRouter(prefix="/me", tags=["organisation"])

InternalUserDep = Annotated[AuthenticatedUser, Depends(require_roles(*INTERNAL_ROLES))]
EvaluatorSearchUserDep = Annotated[
    AuthenticatedUser,
    Depends(
        require_roles(
            UserRole.EVALUATEUR_INTERNE,
            UserRole.DRH,
            UserRole.RECRUTEUR,
            UserRole.MANAGER,
            UserRole.ADMIN,
        )
    ),
]


def _raise_http(exc: service.OrganisationError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"error": exc.message, "code": exc.code},
    )


@router.get(
    "/departments",
    response_model=DepartmentListRead,
    summary="Liste paginée des départements Doxa",
)
def read_departments(
    session: SessionDep,
    _: InternalUserDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DepartmentListRead:
    return service.list_departments(session, limit=limit, offset=offset)


@router.get(
    "/departments/{department_id}",
    response_model=DepartmentDetailRead,
    summary="Détail d'un département avec son catalogue de critères",
)
def read_department_detail(
    department_id: int,
    session: SessionDep,
    _: InternalUserDep,
) -> DepartmentDetailRead:
    try:
        return service.get_department_detail(session, department_id)
    except service.OrganisationError as exc:
        raise _raise_http(exc) from exc


@router.get(
    "/evaluateurs",
    response_model=EvaluatorListRead,
    summary="Recherche paginée des évaluateurs éligibles par compétence et niveau minimal",
)
def read_evaluateurs(
    session: SessionDep,
    _: EvaluatorSearchUserDep,
    competence_id: Annotated[int | None, Query(ge=1)] = None,
    niveau_min: Annotated[int, Query(ge=1, le=5)] = service.ELIGIBLE_EVALUATOR_MIN_LEVEL,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> EvaluatorListRead:
    return service.list_evaluateurs(
        session,
        competence_id=competence_id,
        niveau_min=niveau_min,
        limit=limit,
        offset=offset,
    )


@me_router.get(
    "/perimetre",
    response_model=PerimetreRead,
    summary="Résumé des droits, compétences et contexte de l'utilisateur courant (pour IA/Front)",
)
def read_my_perimetre(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PerimetreRead:
    return service.get_user_perimetre(session, current_user)
