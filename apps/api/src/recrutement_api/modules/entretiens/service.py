"""Règles métier du module entretiens (Étape 7, RG-19 à RG-22, Option B)."""

from __future__ import annotations

import hashlib
import math
import secrets
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import asc, desc, func, text
from sqlmodel import Session, select

from recrutement_api.modules.entretiens.models import (
    AvailabilitySlot,
    CandidateSlotToken,
    Entretien,
    EvaluationAssignment,
    ModaliteEntretien,
    ProposedSlot,
    StatutEntretien,
    StatutEvaluationAssignment,
    StatutProposedSlot,
    TypeEntretien,
)
from recrutement_api.modules.entretiens.ports import (
    ActorContext,
    AuditPort,
    CandidaturePort,
    CompetencePort,
    NotificationPort,
)
from recrutement_api.modules.entretiens.schemas import (
    AssignmentInput,
    AssignmentPreparationInput,
    CandidatReponseAction,
    CandidatureContraintesRead,
    DesistementResultRead,
    EntretienCreateRead,
    EntretienPageRead,
    EntretienRead,
    EvaluationAssignmentRead,
    ProposedSlotInput,
    ProposedSlotRead,
)

MAX_PAGE_SIZE = 100
MIN_EVALUATOR_COMPETENCE_LEVEL = 4
DEFAULT_SLOT_TOKEN_TTL_HOURS = 72
ACTIVE_ENTRETIEN_STATUSES: frozenset[str] = frozenset(
    {
        StatutEntretien.PROPOSE.value,
        StatutEntretien.CONFIRME.value,
        StatutEntretien.REPORT_A_TRAITER.value,
        StatutEntretien.REPROGRAMME.value,
    }
)
ACTIVE_ASSIGNMENT_STATUSES: frozenset[str] = frozenset(
    {
        StatutEvaluationAssignment.ASSIGNEE.value,
        StatutEvaluationAssignment.EN_COURS.value,
    }
)


class EntretienDomainError(Exception):
    """Classe mère des erreurs métier du module entretiens."""


class EntretienNotFoundError(EntretienDomainError):
    """Entretien introuvable."""


class AvailabilitySlotNotFoundError(EntretienDomainError):
    """Plage de disponibilité introuvable."""


class ForbiddenAccessError(EntretienDomainError):
    """Accès interdit au regard du rôle ou du périmètre."""


class InvalidSlotTokenError(EntretienDomainError):
    """Lien email sécurisé invalide, expiré ou déjà utilisé."""


class SlotOverlapError(EntretienDomainError):
    """Chevauchement détecté sur une plage de disponibilité."""


class EvaluatorScheduleConflictError(EntretienDomainError):
    """Conflit de planning : évaluateur déjà engagé sur ce créneau (RG-20)."""


class InsufficientCompetenceError(EntretienDomainError):
    """Évaluateur non qualifié (niveau < 4) sur un critère assigné (RG-19)."""


class InvalidProposedSlotError(EntretienDomainError):
    """La plage choisie n'appartient pas aux `proposed_slots` actifs (Option B)."""


class InvalidEntretienStateError(EntretienDomainError):
    """Action incompatible avec le statut actuel de l'entretien."""


class AssignmentNotFoundError(EntretienDomainError):
    """Affectation d'évaluateur introuvable sur cet entretien."""


def _col(attr: Any) -> Any:
    return attr


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _normalize_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _require_id(entity_id: int | None) -> int:
    if entity_id is None:
        msg = "Identifiant de l'entité absent après persistance."
        raise RuntimeError(msg)
    return entity_id


def _lock_evaluators(session: Session, evaluator_ids: Sequence[int]) -> None:
    """Verrou transactionnel PostgreSQL anti-course lors de la réservation de créneaux."""
    bind = session.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for evaluator_id in sorted(set(evaluator_ids)):
        session.execute(
            text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": 70_000_000 + evaluator_id},
        )


def _assert_evaluators_competent(
    session: Session,
    *,
    assignments: Sequence[AssignmentInput],
    competence_port: CompetencePort,
) -> None:
    for item in assignments:
        if not item.critere_ids:
            continue
        levels = competence_port.get_evaluator_levels(
            session,
            evaluator_id=item.evaluator_id,
            critere_ids=item.critere_ids,
        )
        if levels is None:
            continue
        insufficient = [
            cid for cid in item.critere_ids if levels.get(cid, 0) < MIN_EVALUATOR_COMPETENCE_LEVEL
        ]
        if insufficient:
            msg = (
                f"L'évaluateur {item.evaluator_id} n'atteint pas le niveau "
                f"{MIN_EVALUATOR_COMPETENCE_LEVEL} requis pour : {', '.join(insufficient)}."
            )
            raise InsufficientCompetenceError(msg)


def _assert_no_evaluator_overlap(
    session: Session,
    *,
    evaluator_ids: Sequence[int],
    debut: datetime,
    fin: datetime,
    exclude_entretien_id: int | None = None,
) -> None:
    if not evaluator_ids:
        return
    stmt = (
        select(EvaluationAssignment.evaluator_id, Entretien.id, Entretien.debut, Entretien.fin)
        .join(Entretien, _col(EvaluationAssignment.entretien_id) == _col(Entretien.id))
        .where(
            _col(EvaluationAssignment.evaluator_id).in_(list(evaluator_ids)),
            _col(EvaluationAssignment.status).in_(list(ACTIVE_ASSIGNMENT_STATUSES)),
            _col(Entretien.statut).in_(list(ACTIVE_ENTRETIEN_STATUSES)),
            _col(Entretien.debut) < fin,
            _col(Entretien.fin) > debut,
        )
    )
    if exclude_entretien_id is not None:
        stmt = stmt.where(_col(Entretien.id) != exclude_entretien_id)

    conflict = session.exec(stmt).first()
    if conflict is not None:
        eval_id, other_id, c_start, c_end = conflict
        msg = (
            f"Conflit de planning (RG-20) : l'évaluateur {eval_id} est déjà affecté à "
            f"l'entretien {other_id} ({c_start.isoformat()} - {c_end.isoformat()})."
        )
        raise EvaluatorScheduleConflictError(msg)


def _hydrate_entretiens(
    session: Session,
    entretiens: Sequence[Entretien],
) -> list[EntretienRead]:
    """Hydrate `proposed_slots` et `assignments` en 2 requêtes groupées (zéro N+1)."""
    if not entretiens:
        return []

    ids = [_require_id(item.id) for item in entretiens]
    slots_by_entretien: dict[int, list[ProposedSlotRead]] = defaultdict(list)
    for slot in session.exec(
        select(ProposedSlot)
        .where(_col(ProposedSlot.entretien_id).in_(ids))
        .order_by(asc(_col(ProposedSlot.debut)), asc(_col(ProposedSlot.id)))
    ).all():
        slots_by_entretien[slot.entretien_id].append(ProposedSlotRead.model_validate(slot))

    assignments_by_entretien: dict[int, list[EvaluationAssignmentRead]] = defaultdict(list)
    for assignment in session.exec(
        select(EvaluationAssignment)
        .where(_col(EvaluationAssignment.entretien_id).in_(ids))
        .order_by(asc(_col(EvaluationAssignment.id)))
    ).all():
        assignments_by_entretien[assignment.entretien_id].append(
            EvaluationAssignmentRead.model_validate(assignment)
        )

    return [
        EntretienRead(
            id=_require_id(item.id),
            candidature_id=item.candidature_id,
            offre_id=item.offre_id,
            offre_version_id=item.offre_version_id,
            type=TypeEntretien(item.type),
            duree_minutes=item.duree_minutes,
            modalite=ModaliteEntretien(item.modalite),
            lieu_ou_lien=item.lieu_ou_lien,
            debut=item.debut,
            fin=item.fin,
            statut=StatutEntretien(item.statut),
            consignes_candidat=item.consignes_candidat,
            organise_par=item.organise_par,
            created_at=item.created_at,
            proposed_slots=slots_by_entretien[_require_id(item.id)],
            assignments=assignments_by_entretien[_require_id(item.id)],
        )
        for item in entretiens
    ]


# ---------------------------------------------------------------------------
# Disponibilités
# ---------------------------------------------------------------------------


def list_availability_slots(
    session: Session,
    *,
    user_id: int | None = None,
    debut: datetime | None = None,
    fin: datetime | None = None,
    disponible: bool | None = None,
) -> list[AvailabilitySlot]:
    stmt = select(AvailabilitySlot)
    if user_id is not None:
        stmt = stmt.where(_col(AvailabilitySlot.user_id) == user_id)
    if disponible is not None:
        stmt = stmt.where(_col(AvailabilitySlot.disponible) == disponible)
    if debut is not None:
        stmt = stmt.where(_col(AvailabilitySlot.fin) > _normalize_utc(debut))
    if fin is not None:
        stmt = stmt.where(_col(AvailabilitySlot.debut) < _normalize_utc(fin))
    stmt = stmt.order_by(asc(_col(AvailabilitySlot.debut)), asc(_col(AvailabilitySlot.id)))
    return list(session.exec(stmt).all())


def create_availability_slot(
    session: Session,
    *,
    user_id: int,
    debut: datetime,
    fin: datetime,
    disponible: bool = True,
) -> AvailabilitySlot:
    norm_debut = _normalize_utc(debut)
    norm_fin = _normalize_utc(fin)
    if norm_fin <= norm_debut:
        msg = "L'heure de fin doit être postérieure à l'heure de début."
        raise SlotOverlapError(msg)

    _lock_evaluators(session, (user_id,))
    overlap = session.exec(
        select(AvailabilitySlot).where(
            _col(AvailabilitySlot.user_id) == user_id,
            _col(AvailabilitySlot.disponible) == disponible,
            _col(AvailabilitySlot.debut) < norm_fin,
            _col(AvailabilitySlot.fin) > norm_debut,
        )
    ).first()
    if overlap is not None:
        msg = "Cette plage chevauche une disponibilité existante pour cet utilisateur."
        raise SlotOverlapError(msg)

    slot = AvailabilitySlot(
        user_id=user_id,
        debut=norm_debut,
        fin=norm_fin,
        disponible=disponible,
    )
    session.add(slot)
    session.commit()
    session.refresh(slot)
    return slot


def delete_availability_slot(
    session: Session,
    *,
    slot_id: int,
    actor: ActorContext,
) -> None:
    slot = session.get(AvailabilitySlot, slot_id)
    if slot is None:
        msg = f"Plage de disponibilité {slot_id} introuvable."
        raise AvailabilitySlotNotFoundError(msg)
    if actor.role not in {"evaluateur_interne", "admin"} and slot.user_id != actor.user_id:
        msg = "Vous ne pouvez supprimer que vos propres disponibilités."
        raise ForbiddenAccessError(msg)
    session.delete(slot)
    session.commit()


# ---------------------------------------------------------------------------
# Tokens email sécurisés (Option B)
# ---------------------------------------------------------------------------


def issue_candidate_slot_token(
    session: Session,
    *,
    entretien_id: int,
    candidat_id: int,
    ttl_hours: int = DEFAULT_SLOT_TOKEN_TTL_HOURS,
) -> str:
    """Crée un lien email à usage unique ; seul le hash SHA-256 est stocké."""
    raw_token = secrets.token_urlsafe(32)
    record = CandidateSlotToken(
        entretien_id=entretien_id,
        candidat_id=candidat_id,
        token_hash=_hash_token(raw_token),
        expires_at=_utc_now() + timedelta(hours=ttl_hours),
    )
    session.add(record)
    session.flush()
    return raw_token


def _consume_slot_token(
    session: Session,
    *,
    entretien_id: int,
    raw_token: str,
) -> CandidateSlotToken:
    token_row = session.exec(
        select(CandidateSlotToken).where(
            _col(CandidateSlotToken.token_hash) == _hash_token(raw_token)
        )
    ).first()
    if token_row is None or token_row.entretien_id != entretien_id:
        msg = "Lien de réponse invalide."
        raise InvalidSlotTokenError(msg)
    if token_row.used_at is not None:
        msg = "Ce lien de réponse a déjà été utilisé."
        raise InvalidSlotTokenError(msg)
    if _normalize_utc(token_row.expires_at) <= _utc_now():
        msg = "Ce lien de réponse a expiré."
        raise InvalidSlotTokenError(msg)
    return token_row


# ---------------------------------------------------------------------------
# Entretiens : création, lecture, préparation
# ---------------------------------------------------------------------------


def create_entretien(
    session: Session,
    *,
    candidature_id: int,
    offre_id: int | None,
    offre_version_id: int,
    candidat_id: int | None,
    type_entretien: TypeEntretien,
    duree_minutes: int,
    modalite: ModaliteEntretien,
    lieu_ou_lien: str,
    consignes_candidat: str | None,
    proposed_slots: Sequence[ProposedSlotInput],
    assignments: Sequence[AssignmentInput],
    actor: ActorContext,
    audit_port: AuditPort,
    competence_port: CompetencePort,
    candidature_port: CandidaturePort,
    notification_port: NotificationPort,
    issue_slot_token: bool = True,
    via_ia: bool = False,
) -> EntretienCreateRead:
    primary_index = next(
        (idx for idx, slot in enumerate(proposed_slots) if slot.is_primary),
        0,
    )
    primary_slot = proposed_slots[primary_index]
    primary_debut = _normalize_utc(primary_slot.debut)
    primary_fin = _normalize_utc(primary_slot.fin)

    evaluator_ids = [item.evaluator_id for item in assignments]
    _lock_evaluators(session, evaluator_ids)
    _assert_evaluators_competent(
        session,
        assignments=assignments,
        competence_port=competence_port,
    )
    _assert_no_evaluator_overlap(
        session,
        evaluator_ids=evaluator_ids,
        debut=primary_debut,
        fin=primary_fin,
    )

    resolved_candidat_id = candidat_id
    resolved_offre_id = offre_id
    if resolved_candidat_id is None or resolved_offre_id is None:
        cand_ref = candidature_port.get_candidature(session, candidature_id)
        if cand_ref is not None:
            resolved_candidat_id = resolved_candidat_id or cand_ref.candidat_id
            resolved_offre_id = resolved_offre_id or cand_ref.offre_id

    entretien = Entretien(
        candidature_id=candidature_id,
        offre_id=resolved_offre_id,
        offre_version_id=offre_version_id,
        type=type_entretien.value,
        duree_minutes=duree_minutes,
        modalite=modalite.value,
        lieu_ou_lien=lieu_ou_lien.strip(),
        debut=primary_debut,
        fin=primary_fin,
        statut=StatutEntretien.PROPOSE.value,
        consignes_candidat=consignes_candidat.strip() if consignes_candidat else None,
        organise_par=actor.user_id,
    )
    session.add(entretien)
    session.flush()
    entretien_id = _require_id(entretien.id)

    for idx, slot_in in enumerate(proposed_slots):
        session.add(
            ProposedSlot(
                entretien_id=entretien_id,
                debut=_normalize_utc(slot_in.debut),
                fin=_normalize_utc(slot_in.fin),
                statut=StatutProposedSlot.PROPOSE.value,
                is_primary=(idx == primary_index),
            )
        )

    for assign_in in assignments:
        session.add(
            EvaluationAssignment(
                entretien_id=entretien_id,
                evaluator_id=assign_in.evaluator_id,
                critere_ids=list(assign_in.critere_ids),
                status=StatutEvaluationAssignment.ASSIGNEE.value,
            )
        )

    raw_token: str | None = None
    if issue_slot_token and resolved_candidat_id is not None:
        raw_token = issue_candidate_slot_token(
            session,
            entretien_id=entretien_id,
            candidat_id=resolved_candidat_id,
        )

    candidature_port.update_statut(
        session,
        candidature_id=candidature_id,
        new_statut="ENTRETIEN_PLANIFIE",
        actor=actor,
        via_ia=via_ia,
    )
    audit_port.record_event(
        session,
        action="entretien.creer",
        entity_type="entretien",
        entity_id=entretien_id,
        actor=actor,
        new_status=StatutEntretien.PROPOSE.value,
        offre_id=resolved_offre_id,
        via_ia=via_ia,
        metadata={
            "candidature_id": candidature_id,
            "evaluator_ids": evaluator_ids,
            "proposed_slots_count": len(proposed_slots),
        },
    )
    notification_port.notify_entretien_event(
        session,
        event_type="entretien.convocation",
        entretien_id=entretien_id,
        candidature_id=candidature_id,
        new_debut=primary_debut,
        new_fin=primary_fin,
        evaluator_ids=evaluator_ids,
        slot_token=raw_token,
        metadata={
            "type": type_entretien.value,
            "duree_minutes": duree_minutes,
            "modalite": modalite.value,
            "lieu_ou_lien": entretien.lieu_ou_lien,
            "consignes_candidat": entretien.consignes_candidat,
        },
    )

    session.commit()
    session.refresh(entretien)
    hydrated = _hydrate_entretiens(session, [entretien])[0]
    return EntretienCreateRead(**hydrated.model_dump(), slot_token=raw_token)


def list_entretiens(
    session: Session,
    *,
    actor: ActorContext,
    offre_id: int | None = None,
    evaluateur_id: int | None = None,
    candidature_id: int | None = None,
    target_date: date | None = None,
    statut: StatutEntretien | None = None,
    page: int = 1,
    page_size: int = 20,
) -> EntretienPageRead:
    bounded_page = max(1, page)
    bounded_size = max(1, min(page_size, MAX_PAGE_SIZE))

    stmt = select(Entretien)
    count_stmt = select(func.count(_col(Entretien.id))).select_from(Entretien)

    effective_evaluateur_id = evaluateur_id
    if actor.role == "evaluateur":
        # Cloisonnement : un évaluateur opérationnel ne voit que ses propres entretiens.
        effective_evaluateur_id = actor.user_id

    if effective_evaluateur_id is not None:
        assigned_sq = (
            select(_col(EvaluationAssignment.entretien_id))
            .where(_col(EvaluationAssignment.evaluator_id) == effective_evaluateur_id)
            .distinct()
            .subquery()
        )
        stmt = stmt.where(_col(Entretien.id).in_(select(assigned_sq.c.entretien_id)))
        count_stmt = count_stmt.where(_col(Entretien.id).in_(select(assigned_sq.c.entretien_id)))

    if offre_id is not None:
        stmt = stmt.where(_col(Entretien.offre_id) == offre_id)
        count_stmt = count_stmt.where(_col(Entretien.offre_id) == offre_id)
    if candidature_id is not None:
        stmt = stmt.where(_col(Entretien.candidature_id) == candidature_id)
        count_stmt = count_stmt.where(_col(Entretien.candidature_id) == candidature_id)
    if statut is not None:
        stmt = stmt.where(_col(Entretien.statut) == statut.value)
        count_stmt = count_stmt.where(_col(Entretien.statut) == statut.value)
    if target_date is not None:
        day_start = datetime.combine(target_date, time.min, tzinfo=UTC)
        day_end = day_start + timedelta(days=1)
        stmt = stmt.where(_col(Entretien.debut) >= day_start, _col(Entretien.debut) < day_end)
        count_stmt = count_stmt.where(
            _col(Entretien.debut) >= day_start,
            _col(Entretien.debut) < day_end,
        )

    total = int(session.exec(count_stmt).one())
    rows = list(
        session.exec(
            stmt.order_by(asc(_col(Entretien.debut)), asc(_col(Entretien.id)))
            .offset((bounded_page - 1) * bounded_size)
            .limit(bounded_size)
        ).all()
    )
    items = _hydrate_entretiens(session, rows)
    total_pages = math.ceil(total / bounded_size) if total > 0 else 0

    return EntretienPageRead(
        items=items,
        total=total,
        page=bounded_page,
        page_size=bounded_size,
        total_pages=total_pages,
    )


def get_entretien_detail(
    session: Session,
    *,
    entretien_id: int,
    actor: ActorContext,
    candidature_port: CandidaturePort,
) -> EntretienRead:
    entretien = session.get(Entretien, entretien_id)
    if entretien is None:
        msg = f"Entretien {entretien_id} introuvable."
        raise EntretienNotFoundError(msg)

    hydrated = _hydrate_entretiens(session, [entretien])[0]

    if actor.role == "evaluateur":
        is_assigned = any(
            a.evaluator_id == actor.user_id and a.status != StatutEvaluationAssignment.REVOQUEE
            for a in hydrated.assignments
        )
        if not is_assigned:
            msg = "Accès interdit à cet entretien."
            raise ForbiddenAccessError(msg)
    elif actor.role == "candidat":
        cand_ref = candidature_port.get_candidature(session, entretien.candidature_id)
        if cand_ref is None or actor.candidat_id != cand_ref.candidat_id:
            msg = "Accès interdit à cet entretien."
            raise ForbiddenAccessError(msg)

    return hydrated


def update_entretien_preparation(
    session: Session,
    *,
    entretien_id: int,
    consignes_candidat: str | None,
    preparations: Sequence[AssignmentPreparationInput],
    actor: ActorContext,
    audit_port: AuditPort,
    via_ia: bool = False,
) -> EntretienRead:
    entretien = session.get(Entretien, entretien_id)
    if entretien is None:
        msg = f"Entretien {entretien_id} introuvable."
        raise EntretienNotFoundError(msg)

    assignments = {
        a.evaluator_id: a
        for a in session.exec(
            select(EvaluationAssignment).where(
                _col(EvaluationAssignment.entretien_id) == entretien_id,
                _col(EvaluationAssignment.status) != StatutEvaluationAssignment.REVOQUEE.value,
            )
        ).all()
    }
    for prep in preparations:
        assignment = assignments.get(prep.evaluator_id)
        if assignment is None:
            msg = (
                f"Aucune affectation active pour l'évaluateur {prep.evaluator_id} "
                f"sur l'entretien {entretien_id}."
            )
            raise AssignmentNotFoundError(msg)
        assignment.questions_json = [q.model_dump() for q in prep.questions]
        session.add(assignment)

    if consignes_candidat is not None:
        entretien.consignes_candidat = consignes_candidat.strip() or None
        session.add(entretien)

    audit_port.record_event(
        session,
        action="entretien.preparation_mise_a_jour",
        entity_type="entretien",
        entity_id=entretien_id,
        actor=actor,
        offre_id=entretien.offre_id,
        via_ia=via_ia,
        metadata={"evaluator_ids": [p.evaluator_id for p in preparations]},
    )

    session.commit()
    session.refresh(entretien)
    return _hydrate_entretiens(session, [entretien])[0]


# ---------------------------------------------------------------------------
# Option B verrouillée côté Candidat
# ---------------------------------------------------------------------------


def submit_candidat_reponse(
    session: Session,
    *,
    entretien_id: int,
    action: CandidatReponseAction,
    proposed_slot_id: int | None,
    commentaire: str | None,
    actor: ActorContext | None,
    raw_token: str | None,
    audit_port: AuditPort,
    candidature_port: CandidaturePort,
    notification_port: NotificationPort,
) -> EntretienRead:
    """Applique une réponse candidat strictement bornée aux `proposed_slots` (Option B)."""
    token_row: CandidateSlotToken | None = None
    effective_actor: ActorContext

    if raw_token is not None:
        token_row = _consume_slot_token(session, entretien_id=entretien_id, raw_token=raw_token)
        effective_actor = ActorContext(
            user_id=0,
            role="candidat",
            candidat_id=token_row.candidat_id,
        )
    elif actor is not None:
        if actor.role != "candidat":
            msg = "Seul le candidat concerné peut répondre à un créneau."
            raise ForbiddenAccessError(msg)
        effective_actor = actor
    else:
        msg = "Authentification JWT ou lien email sécurisé requis."
        raise InvalidSlotTokenError(msg)

    entretien = session.get(Entretien, entretien_id)
    if entretien is None:
        msg = f"Entretien {entretien_id} introuvable."
        raise EntretienNotFoundError(msg)

    if token_row is None:
        cand_ref = candidature_port.get_candidature(session, entretien.candidature_id)
        if cand_ref is not None and effective_actor.candidat_id != cand_ref.candidat_id:
            msg = "Accès interdit à cet entretien."
            raise ForbiddenAccessError(msg)

    if entretien.statut in (StatutEntretien.ANNULE.value, StatutEntretien.REALISE.value):
        msg = f"Impossible de répondre à un entretien en statut {entretien.statut}."
        raise InvalidEntretienStateError(msg)

    slots = list(
        session.exec(
            select(ProposedSlot).where(_col(ProposedSlot.entretien_id) == entretien_id)
        ).all()
    )
    active_assignments = list(
        session.exec(
            select(EvaluationAssignment).where(
                _col(EvaluationAssignment.entretien_id) == entretien_id,
                _col(EvaluationAssignment.status).in_(list(ACTIVE_ASSIGNMENT_STATUSES)),
            )
        ).all()
    )
    evaluator_ids = [a.evaluator_id for a in active_assignments]

    old_status = entretien.statut
    old_debut = entretien.debut
    old_fin = entretien.fin

    if action == CandidatReponseAction.CONFIRMER:
        primary_slot = next(
            (s for s in slots if s.is_primary and s.statut == StatutProposedSlot.PROPOSE.value),
            None,
        )
        if primary_slot is not None:
            for slot in slots:
                if slot.id == primary_slot.id:
                    slot.statut = StatutProposedSlot.ACCEPTE.value
                elif slot.statut == StatutProposedSlot.PROPOSE.value:
                    slot.statut = StatutProposedSlot.EXPIRE.value
                session.add(slot)
        entretien.statut = StatutEntretien.CONFIRME.value
        event_type = "entretien.confirme"
        candidature_new_status = "ENTRETIEN_PLANIFIE"

    elif action == CandidatReponseAction.CHOISIR_PLAGE:
        chosen = next(
            (
                s
                for s in slots
                if s.id == proposed_slot_id and s.statut == StatutProposedSlot.PROPOSE.value
            ),
            None,
        )
        if chosen is None:
            msg = (
                "La plage demandée ne fait pas partie des créneaux proposés actifs "
                "pour cet entretien (Option B : saisie libre interdite)."
            )
            raise InvalidProposedSlotError(msg)

        _lock_evaluators(session, evaluator_ids)
        _assert_no_evaluator_overlap(
            session,
            evaluator_ids=evaluator_ids,
            debut=_normalize_utc(chosen.debut),
            fin=_normalize_utc(chosen.fin),
            exclude_entretien_id=entretien_id,
        )

        for slot in slots:
            if slot.id == chosen.id:
                slot.statut = StatutProposedSlot.ACCEPTE.value
                slot.is_primary = True
            else:
                slot.is_primary = False
                if slot.statut in (
                    StatutProposedSlot.PROPOSE.value,
                    StatutProposedSlot.ACCEPTE.value,
                ):
                    slot.statut = StatutProposedSlot.EXPIRE.value
            session.add(slot)

        entretien.debut = _normalize_utc(chosen.debut)
        entretien.fin = _normalize_utc(chosen.fin)
        entretien.statut = StatutEntretien.CONFIRME.value
        event_type = "entretien.plage_modifiee"
        candidature_new_status = "ENTRETIEN_PLANIFIE"

    else:  # AUCUNE_PLAGE
        for slot in slots:
            if slot.statut == StatutProposedSlot.PROPOSE.value:
                slot.statut = StatutProposedSlot.REFUSE.value
                session.add(slot)
        entretien.statut = StatutEntretien.REPORT_A_TRAITER.value
        event_type = "entretien.report_a_traiter"
        candidature_new_status = "REPORT_A_TRAITER"

    session.add(entretien)
    if token_row is not None:
        token_row.used_at = _utc_now()
        session.add(token_row)

    candidature_port.update_statut(
        session,
        candidature_id=entretien.candidature_id,
        new_statut=candidature_new_status,
        actor=effective_actor,
        motif=commentaire,
    )
    audit_port.record_event(
        session,
        action=f"entretien.candidat_{action.value.lower()}",
        entity_type="entretien",
        entity_id=entretien_id,
        actor=effective_actor,
        old_status=old_status,
        new_status=entretien.statut,
        motif=commentaire,
        offre_id=entretien.offre_id,
        metadata={
            "proposed_slot_id": proposed_slot_id,
            "via_email_token": token_row is not None,
        },
    )
    notification_port.notify_entretien_event(
        session,
        event_type=event_type,
        entretien_id=entretien_id,
        candidature_id=entretien.candidature_id,
        old_debut=old_debut,
        old_fin=old_fin,
        new_debut=entretien.debut,
        new_fin=entretien.fin,
        evaluator_ids=evaluator_ids,
        metadata={"commentaire": commentaire},
    )

    session.commit()
    session.refresh(entretien)
    return _hydrate_entretiens(session, [entretien])[0]


# ---------------------------------------------------------------------------
# Reprogrammation atomique & Désistement d'urgence (cas Mehdi)
# ---------------------------------------------------------------------------


def reprogrammer_entretien(
    session: Session,
    *,
    entretien_id: int,
    debut: datetime,
    fin: datetime,
    motif: str,
    modalite: ModaliteEntretien | None,
    lieu_ou_lien: str | None,
    alternative_slots: Sequence[ProposedSlotInput],
    assignments: Sequence[AssignmentInput] | None,
    actor: ActorContext,
    audit_port: AuditPort,
    competence_port: CompetencePort,
    candidature_port: CandidaturePort,
    notification_port: NotificationPort,
    via_ia: bool = False,
) -> EntretienRead:
    entretien = session.get(Entretien, entretien_id)
    if entretien is None:
        msg = f"Entretien {entretien_id} introuvable."
        raise EntretienNotFoundError(msg)

    norm_debut = _normalize_utc(debut)
    norm_fin = _normalize_utc(fin)

    existing_assignments = list(
        session.exec(
            select(EvaluationAssignment).where(
                _col(EvaluationAssignment.entretien_id) == entretien_id
            )
        ).all()
    )

    if assignments is not None:
        target_evaluator_ids = [item.evaluator_id for item in assignments]
        _lock_evaluators(session, target_evaluator_ids)
        _assert_evaluators_competent(
            session,
            assignments=assignments,
            competence_port=competence_port,
        )
    else:
        target_evaluator_ids = [
            a.evaluator_id for a in existing_assignments if a.status in ACTIVE_ASSIGNMENT_STATUSES
        ]
        _lock_evaluators(session, target_evaluator_ids)

    _assert_no_evaluator_overlap(
        session,
        evaluator_ids=target_evaluator_ids,
        debut=norm_debut,
        fin=norm_fin,
        exclude_entretien_id=entretien_id,
    )

    old_status = entretien.statut
    old_debut = entretien.debut
    old_fin = entretien.fin
    old_evaluators = [
        a.evaluator_id for a in existing_assignments if a.status in ACTIVE_ASSIGNMENT_STATUSES
    ]

    # Expire toutes les anciennes plages proposées/acceptées (aucune ambiguïté).
    for old_slot in session.exec(
        select(ProposedSlot).where(_col(ProposedSlot.entretien_id) == entretien_id)
    ).all():
        old_slot.is_primary = False
        if old_slot.statut in (
            StatutProposedSlot.PROPOSE.value,
            StatutProposedSlot.ACCEPTE.value,
        ):
            old_slot.statut = StatutProposedSlot.EXPIRE.value
        session.add(old_slot)

    session.add(
        ProposedSlot(
            entretien_id=entretien_id,
            debut=norm_debut,
            fin=norm_fin,
            statut=StatutProposedSlot.PROPOSE.value,
            is_primary=True,
        )
    )
    for alt in alternative_slots:
        session.add(
            ProposedSlot(
                entretien_id=entretien_id,
                debut=_normalize_utc(alt.debut),
                fin=_normalize_utc(alt.fin),
                statut=StatutProposedSlot.PROPOSE.value,
                is_primary=False,
            )
        )

    # Met à jour les affectations : révoque immédiatement tout évaluateur remplacé (anti-faille).
    if assignments is not None:
        by_evaluator = {a.evaluator_id: a for a in existing_assignments}
        kept_ids = {item.evaluator_id for item in assignments}
        for existing in existing_assignments:
            if (
                existing.evaluator_id not in kept_ids
                and existing.status != StatutEvaluationAssignment.SOUMISE.value
            ):
                existing.status = StatutEvaluationAssignment.REVOQUEE.value
                session.add(existing)
        for item in assignments:
            existing_match = by_evaluator.get(item.evaluator_id)
            if existing_match is not None:
                existing_match.critere_ids = list(item.critere_ids)
                if existing_match.status == StatutEvaluationAssignment.REVOQUEE.value:
                    existing_match.status = StatutEvaluationAssignment.ASSIGNEE.value
                session.add(existing_match)
            else:
                session.add(
                    EvaluationAssignment(
                        entretien_id=entretien_id,
                        evaluator_id=item.evaluator_id,
                        critere_ids=list(item.critere_ids),
                        status=StatutEvaluationAssignment.ASSIGNEE.value,
                    )
                )

    entretien.debut = norm_debut
    entretien.fin = norm_fin
    entretien.duree_minutes = max(1, int((norm_fin - norm_debut).total_seconds() // 60))
    if modalite is not None:
        entretien.modalite = modalite.value
    if lieu_ou_lien is not None:
        entretien.lieu_ou_lien = lieu_ou_lien.strip()
    entretien.statut = StatutEntretien.REPROGRAMME.value
    session.add(entretien)

    candidature_port.update_statut(
        session,
        candidature_id=entretien.candidature_id,
        new_statut="REPROGRAMME",
        actor=actor,
        via_ia=via_ia,
        motif=motif,
    )
    audit_port.record_event(
        session,
        action="entretien.reprogrammer",
        entity_type="entretien",
        entity_id=entretien_id,
        actor=actor,
        old_status=old_status,
        new_status=StatutEntretien.REPROGRAMME.value,
        motif=motif,
        offre_id=entretien.offre_id,
        via_ia=via_ia,
        metadata={
            "old_debut": old_debut.isoformat(),
            "old_fin": old_fin.isoformat(),
            "new_debut": norm_debut.isoformat(),
            "new_fin": norm_fin.isoformat(),
            "old_evaluator_ids": old_evaluators,
            "new_evaluator_ids": target_evaluator_ids,
        },
    )
    notification_port.notify_entretien_event(
        session,
        event_type="entretien.reprogramme",
        entretien_id=entretien_id,
        candidature_id=entretien.candidature_id,
        old_debut=old_debut,
        old_fin=old_fin,
        new_debut=norm_debut,
        new_fin=norm_fin,
        evaluator_ids=sorted(set(old_evaluators) | set(target_evaluator_ids)),
        metadata={"motif": motif},
    )

    session.commit()
    session.refresh(entretien)
    return _hydrate_entretiens(session, [entretien])[0]


def _mark_interval_unavailable(
    session: Session,
    *,
    evaluator_id: int,
    debut: datetime,
    fin: datetime,
) -> None:
    """Découpe proprement les disponibilités qui chevauchent et marque la plage indisponible."""
    overlapping = list(
        session.exec(
            select(AvailabilitySlot).where(
                _col(AvailabilitySlot.user_id) == evaluator_id,
                _col(AvailabilitySlot.disponible).is_(True),
                _col(AvailabilitySlot.debut) < fin,
                _col(AvailabilitySlot.fin) > debut,
            )
        ).all()
    )
    for slot in overlapping:
        slot_debut = _normalize_utc(slot.debut)
        slot_fin = _normalize_utc(slot.fin)
        session.delete(slot)
        if slot_debut < debut:
            session.add(
                AvailabilitySlot(
                    user_id=evaluator_id,
                    debut=slot_debut,
                    fin=debut,
                    disponible=True,
                )
            )
        if slot_fin > fin:
            session.add(
                AvailabilitySlot(
                    user_id=evaluator_id,
                    debut=fin,
                    fin=slot_fin,
                    disponible=True,
                )
            )
    session.add(
        AvailabilitySlot(
            user_id=evaluator_id,
            debut=debut,
            fin=fin,
            disponible=False,
        )
    )


def declare_desistement(
    session: Session,
    *,
    evaluator_id: int,
    debut: datetime,
    fin: datetime,
    motif: str,
    actor: ActorContext,
    audit_port: AuditPort,
    candidature_port: CandidaturePort,
    notification_port: NotificationPort,
    via_ia: bool = False,
) -> DesistementResultRead:
    """Déclare un désistement d'urgence et retourne les entretiens impactés (RG-22)."""
    norm_debut = _normalize_utc(debut)
    norm_fin = _normalize_utc(fin)

    _lock_evaluators(session, (evaluator_id,))
    _mark_interval_unavailable(
        session,
        evaluator_id=evaluator_id,
        debut=norm_debut,
        fin=norm_fin,
    )

    impacted_rows = list(
        session.exec(
            select(Entretien)
            .join(
                EvaluationAssignment, _col(EvaluationAssignment.entretien_id) == _col(Entretien.id)
            )
            .where(
                _col(EvaluationAssignment.evaluator_id) == evaluator_id,
                _col(EvaluationAssignment.status).in_(list(ACTIVE_ASSIGNMENT_STATUSES)),
                _col(Entretien.statut).in_(list(ACTIVE_ENTRETIEN_STATUSES)),
                _col(Entretien.debut) < norm_fin,
                _col(Entretien.fin) > norm_debut,
            )
            .order_by(asc(_col(Entretien.debut)), asc(_col(Entretien.id)))
            .distinct()
        ).all()
    )

    for entretien in impacted_rows:
        old_status = entretien.statut
        entretien_id = _require_id(entretien.id)
        entretien.statut = StatutEntretien.REPORT_A_TRAITER.value
        session.add(entretien)

        candidature_port.update_statut(
            session,
            candidature_id=entretien.candidature_id,
            new_statut="REPORT_A_TRAITER",
            actor=actor,
            via_ia=via_ia,
            motif=motif,
        )
        audit_port.record_event(
            session,
            action="entretien.desistement",
            entity_type="entretien",
            entity_id=entretien_id,
            actor=actor,
            old_status=old_status,
            new_status=StatutEntretien.REPORT_A_TRAITER.value,
            motif=motif,
            offre_id=entretien.offre_id,
            via_ia=via_ia,
            metadata={
                "evaluator_id": evaluator_id,
                "unavail_debut": norm_debut.isoformat(),
                "unavail_fin": norm_fin.isoformat(),
            },
        )
        notification_port.notify_entretien_event(
            session,
            event_type="entretien.desistement_alerte",
            entretien_id=entretien_id,
            candidature_id=entretien.candidature_id,
            old_debut=entretien.debut,
            old_fin=entretien.fin,
            evaluator_ids=(evaluator_id,),
            metadata={"motif": motif},
        )

    session.commit()
    hydrated = _hydrate_entretiens(session, impacted_rows)
    return DesistementResultRead(
        evaluator_id=evaluator_id,
        debut=norm_debut,
        fin=norm_fin,
        motif=motif,
        impacted_entretiens=hydrated,
        impacted_count=len(hydrated),
    )


def get_candidature_contraintes(
    session: Session,
    *,
    candidature_id: int,
) -> CandidatureContraintesRead:
    """Expose les contraintes et réponses de créneaux d'un candidat pour l'Agent A7."""
    entretiens = list(
        session.exec(
            select(Entretien)
            .where(_col(Entretien.candidature_id) == candidature_id)
            .order_by(desc(_col(Entretien.debut)), asc(_col(Entretien.id)))
        ).all()
    )
    if not entretiens:
        return CandidatureContraintesRead(
            candidature_id=candidature_id,
            entretiens_statuts={},
            accepted_slots=[],
            refused_slots=[],
            has_report_a_traiter=False,
            total_entretiens=0,
        )

    ids = [_require_id(e.id) for e in entretiens]
    slots = list(
        session.exec(
            select(ProposedSlot)
            .where(_col(ProposedSlot.entretien_id).in_(ids))
            .order_by(asc(_col(ProposedSlot.debut)), asc(_col(ProposedSlot.id)))
        ).all()
    )

    accepted = [
        ProposedSlotRead.model_validate(s)
        for s in slots
        if s.statut == StatutProposedSlot.ACCEPTE.value
    ]
    refused = [
        ProposedSlotRead.model_validate(s)
        for s in slots
        if s.statut == StatutProposedSlot.REFUSE.value
    ]
    statuts = {_require_id(e.id): StatutEntretien(e.statut) for e in entretiens}

    return CandidatureContraintesRead(
        candidature_id=candidature_id,
        entretiens_statuts=statuts,
        accepted_slots=accepted,
        refused_slots=refused,
        has_report_a_traiter=any(st == StatutEntretien.REPORT_A_TRAITER for st in statuts.values()),
        total_entretiens=len(entretiens),
    )
