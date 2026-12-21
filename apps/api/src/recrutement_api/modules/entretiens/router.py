"""Routes HTTP du module entretiens & disponibilités (Étape 7, Option B)."""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from recrutement_api.core.db import SessionDep
from recrutement_api.modules.entretiens import service
from recrutement_api.modules.entretiens.models import StatutEntretien
from recrutement_api.modules.entretiens.ports import (
    ActorContext,
    AuditPort,
    CandidaturePort,
    CompetencePort,
    NotificationPort,
    get_audit_port,
    get_candidature_port,
    get_competence_port,
    get_current_actor,
    get_notification_port,
    get_optional_actor,
)
from recrutement_api.modules.entretiens.schemas import (
    AvailabilitySlotCreate,
    AvailabilitySlotRead,
    CandidatReponseRequest,
    CandidatureContraintesRead,
    DesistementRequest,
    DesistementResultRead,
    EntretienCreate,
    EntretienCreateRead,
    EntretienPageRead,
    EntretienPreparationUpdate,
    EntretienRead,
    EntretienReprogrammerRequest,
)

# Pas de préfixe unique : l'issue #9 expose `/disponibilites`, `/entretiens`
# et `/candidatures/{id}/contraintes` sous `/api`.
router = APIRouter(tags=["entretiens"])

ActorDep = Annotated[ActorContext, Depends(get_current_actor)]
OptionalActorDep = Annotated[ActorContext | None, Depends(get_optional_actor)]
AuditDep = Annotated[AuditPort, Depends(get_audit_port)]
CompetenceDep = Annotated[CompetencePort, Depends(get_competence_port)]
CandidatureDep = Annotated[CandidaturePort, Depends(get_candidature_port)]
NotificationDep = Annotated[NotificationPort, Depends(get_notification_port)]

INTERNAL_VIEW_ROLES = frozenset(
    {"evaluateur_interne", "evaluateur", "recruteur", "drh", "manager", "admin"}
)
PLANNING_ROLES = frozenset({"evaluateur_interne", "recruteur", "admin"})
DISPO_WRITE_ROLES = frozenset({"evaluateur_interne", "evaluateur", "admin"})
PREPARATION_ROLES = frozenset({"evaluateur_interne", "recruteur", "admin"})


def _ensure_role(actor: ActorContext, allowed_roles: frozenset[str]) -> None:
    if actor.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Droits insuffisants pour cette action.",
        )


# ---------------------------------------------------------------------------
# Disponibilités
# ---------------------------------------------------------------------------


@router.get(
    "/disponibilites",
    response_model=list[AvailabilitySlotRead],
    summary="Lister les disponibilités des évaluateurs",
)
def get_disponibilites(
    session: SessionDep,
    actor: ActorDep,
    user_id: Annotated[int | None, Query(gt=0)] = None,
    debut: Annotated[datetime | None, Query()] = None,
    fin: Annotated[datetime | None, Query()] = None,
    disponible: Annotated[bool | None, Query()] = None,
) -> list[AvailabilitySlotRead]:
    _ensure_role(actor, INTERNAL_VIEW_ROLES)
    effective_user_id = actor.user_id if actor.role == "evaluateur" else user_id
    slots = service.list_availability_slots(
        session,
        user_id=effective_user_id,
        debut=debut,
        fin=fin,
        disponible=disponible,
    )
    return [AvailabilitySlotRead.model_validate(slot) for slot in slots]


@router.post(
    "/disponibilites",
    response_model=AvailabilitySlotRead,
    status_code=status.HTTP_201_CREATED,
    summary="Déclarer une plage de disponibilité (409 si chevauchement)",
)
def post_disponibilite(
    payload: AvailabilitySlotCreate,
    session: SessionDep,
    actor: ActorDep,
) -> AvailabilitySlotRead:
    _ensure_role(actor, DISPO_WRITE_ROLES)
    if actor.role == "evaluateur" and payload.user_id != actor.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Un évaluateur ne peut déclarer que ses propres disponibilités.",
        )
    try:
        slot = service.create_availability_slot(
            session,
            user_id=payload.user_id,
            debut=payload.debut,
            fin=payload.fin,
            disponible=payload.disponible,
        )
    except service.SlotOverlapError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return AvailabilitySlotRead.model_validate(slot)


@router.delete(
    "/disponibilites/{slot_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprimer une plage de disponibilité",
)
def delete_disponibilite(
    slot_id: int,
    session: SessionDep,
    actor: ActorDep,
) -> Response:
    _ensure_role(actor, DISPO_WRITE_ROLES)
    try:
        service.delete_availability_slot(session, slot_id=slot_id, actor=actor)
    except service.AvailabilitySlotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except service.ForbiddenAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Entretiens & Désistement (route statique avant /{entretien_id})
# ---------------------------------------------------------------------------


@router.post(
    "/entretiens/desistement",
    response_model=DesistementResultRead,
    summary="Déclarer un désistement d'urgence évaluateur et lister les entretiens impactés",
)
def post_desistement(
    payload: DesistementRequest,
    session: SessionDep,
    actor: ActorDep,
    audit_port: AuditDep,
    candidature_port: CandidatureDep,
    notification_port: NotificationDep,
) -> DesistementResultRead:
    _ensure_role(actor, DISPO_WRITE_ROLES)
    target_evaluator_id = payload.evaluator_id or actor.user_id
    if actor.role == "evaluateur" and target_evaluator_id != actor.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Un évaluateur ne peut déclarer un désistement que pour lui-même.",
        )
    return service.declare_desistement(
        session,
        evaluator_id=target_evaluator_id,
        debut=payload.debut,
        fin=payload.fin,
        motif=payload.motif,
        actor=actor,
        audit_port=audit_port,
        candidature_port=candidature_port,
        notification_port=notification_port,
        via_ia=payload.via_ia,
    )


@router.get(
    "/entretiens",
    response_model=EntretienPageRead,
    summary="Lister les entretiens avec filtres (offre_id, evaluateur_id, date, statut)",
)
def get_entretiens(
    session: SessionDep,
    actor: ActorDep,
    offre_id: Annotated[int | None, Query(gt=0)] = None,
    evaluateur_id: Annotated[int | None, Query(gt=0)] = None,
    candidature_id: Annotated[int | None, Query(gt=0)] = None,
    target_date: Annotated[date | None, Query(alias="date")] = None,
    statut: Annotated[StatutEntretien | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=service.MAX_PAGE_SIZE)] = 20,
) -> EntretienPageRead:
    _ensure_role(actor, INTERNAL_VIEW_ROLES)
    return service.list_entretiens(
        session,
        actor=actor,
        offre_id=offre_id,
        evaluateur_id=evaluateur_id,
        candidature_id=candidature_id,
        target_date=target_date,
        statut=statut,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/entretiens",
    response_model=EntretienCreateRead,
    status_code=status.HTTP_201_CREATED,
    summary="Planifier un entretien avec plages proposées (Option B) et vérification conflits",
)
def post_entretien(
    payload: EntretienCreate,
    session: SessionDep,
    actor: ActorDep,
    audit_port: AuditDep,
    competence_port: CompetenceDep,
    candidature_port: CandidatureDep,
    notification_port: NotificationDep,
) -> EntretienCreateRead:
    _ensure_role(actor, PLANNING_ROLES)
    try:
        return service.create_entretien(
            session,
            candidature_id=payload.candidature_id,
            offre_id=payload.offre_id,
            offre_version_id=payload.offre_version_id,
            candidat_id=payload.candidat_id,
            type_entretien=payload.type,
            duree_minutes=payload.duree_minutes,
            modalite=payload.modalite,
            lieu_ou_lien=payload.lieu_ou_lien,
            consignes_candidat=payload.consignes_candidat,
            proposed_slots=payload.proposed_slots,
            assignments=payload.assignments,
            actor=actor,
            audit_port=audit_port,
            competence_port=competence_port,
            candidature_port=candidature_port,
            notification_port=notification_port,
            issue_slot_token=payload.issue_slot_token,
            via_ia=payload.via_ia,
        )
    except service.EvaluatorScheduleConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except service.InsufficientCompetenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/entretiens/{entretien_id}",
    response_model=EntretienRead,
    summary="Consulter le détail d'un entretien, ses plages proposées et ses affectations",
)
def get_entretien(
    entretien_id: int,
    session: SessionDep,
    actor: ActorDep,
    candidature_port: CandidatureDep,
) -> EntretienRead:
    if actor.role != "candidat":
        _ensure_role(actor, INTERNAL_VIEW_ROLES)
    try:
        return service.get_entretien_detail(
            session,
            entretien_id=entretien_id,
            actor=actor,
            candidature_port=candidature_port,
        )
    except service.EntretienNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except service.ForbiddenAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.put(
    "/entretiens/{entretien_id}/preparation",
    response_model=EntretienRead,
    summary="Enregistrer les questions de préparation générées pour les évaluateurs",
)
def put_entretien_preparation(
    entretien_id: int,
    payload: EntretienPreparationUpdate,
    session: SessionDep,
    actor: ActorDep,
    audit_port: AuditDep,
) -> EntretienRead:
    _ensure_role(actor, PREPARATION_ROLES)
    try:
        return service.update_entretien_preparation(
            session,
            entretien_id=entretien_id,
            consignes_candidat=payload.consignes_candidat,
            preparations=payload.preparations,
            actor=actor,
            audit_port=audit_port,
            via_ia=payload.via_ia,
        )
    except (service.EntretienNotFoundError, service.AssignmentNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/entretiens/{entretien_id}/candidat-reponse",
    response_model=EntretienRead,
    summary="Réponse candidat Option B (CONFIRMER / CHOISIR_PLAGE / AUCUNE_PLAGE)",
)
def post_candidat_reponse(
    entretien_id: int,
    payload: CandidatReponseRequest,
    session: SessionDep,
    actor: OptionalActorDep,
    audit_port: AuditDep,
    candidature_port: CandidatureDep,
    notification_port: NotificationDep,
) -> EntretienRead:
    try:
        return service.submit_candidat_reponse(
            session,
            entretien_id=entretien_id,
            action=payload.action,
            proposed_slot_id=payload.proposed_slot_id,
            commentaire=payload.commentaire,
            actor=actor,
            raw_token=payload.token,
            audit_port=audit_port,
            candidature_port=candidature_port,
            notification_port=notification_port,
        )
    except service.InvalidSlotTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    except service.ForbiddenAccessError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except service.EntretienNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (service.EvaluatorScheduleConflictError, service.InvalidEntretienStateError) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except service.InvalidProposedSlotError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/entretiens/{entretien_id}/reprogrammer",
    response_model=EntretienRead,
    summary="Reprogrammer atomiquement un entretien (audit + notif + révocation remplacés)",
)
def post_reprogrammer_entretien(
    entretien_id: int,
    payload: EntretienReprogrammerRequest,
    session: SessionDep,
    actor: ActorDep,
    audit_port: AuditDep,
    competence_port: CompetenceDep,
    candidature_port: CandidatureDep,
    notification_port: NotificationDep,
) -> EntretienRead:
    _ensure_role(actor, PLANNING_ROLES)
    try:
        return service.reprogrammer_entretien(
            session,
            entretien_id=entretien_id,
            debut=payload.debut,
            fin=payload.fin,
            motif=payload.motif,
            modalite=payload.modalite,
            lieu_ou_lien=payload.lieu_ou_lien,
            alternative_slots=payload.alternative_slots,
            assignments=payload.assignments,
            actor=actor,
            audit_port=audit_port,
            competence_port=competence_port,
            candidature_port=candidature_port,
            notification_port=notification_port,
            via_ia=payload.via_ia,
        )
    except service.EntretienNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except service.EvaluatorScheduleConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except service.InsufficientCompetenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/candidatures/{candidature_id}/contraintes",
    response_model=CandidatureContraintesRead,
    summary="Consulter les préférences et réponses créneaux d'une candidature (Agent A7)",
)
def get_candidature_contraintes(
    candidature_id: int,
    session: SessionDep,
    actor: ActorDep,
) -> CandidatureContraintesRead:
    _ensure_role(actor, INTERNAL_VIEW_ROLES)
    return service.get_candidature_contraintes(session, candidature_id=candidature_id)
