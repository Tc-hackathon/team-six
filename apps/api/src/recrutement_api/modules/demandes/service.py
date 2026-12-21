"""Logique métier du module demandes : pondération, versioning immuable et examen DRH."""

from collections import defaultdict
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import func
from sqlmodel import Session, col, select

from recrutement_api.modules.audit import AuditActor, record_audit_event
from recrutement_api.modules.auth import AuthenticatedUser, UserRole
from recrutement_api.modules.demandes.errors import (
    DemandeConflictError,
    DemandeForbiddenError,
    DemandeNotFoundError,
    DemandeValidationError,
)
from recrutement_api.modules.demandes.models import (
    CritereCategorie,
    Demande,
    DemandeCause,
    DemandeCritere,
    DemandePrecision,
    DemandeStatus,
    FicheVersion,
    ModeVerification,
    utcnow,
)
from recrutement_api.modules.demandes.schemas import (
    CritereInput,
    DemandeCreate,
    DemandeCritereRead,
    DemandeDetailRead,
    DemandeListRead,
    DemandePrecisionRead,
    DemandeSummaryRead,
    ExamenDecision,
    ExaminerDemandeRequest,
    FicheVersionInput,
    FicheVersionRead,
    LangueExigee,
    LieuRepartition,
    NewVersionRequest,
    RepondrePrecisionsRequest,
)

HUNDRED = Decimal("100.00")
TWO_PLACES = Decimal("0.01")

# Libellés explicites garantissant la distinction PRECISION_DEMANDEE ≠ REFUSEE (cas Nassim).
STATUT_LABELS: dict[DemandeStatus, str] = {
    DemandeStatus.BROUILLON: "Brouillon",
    DemandeStatus.EN_EXAMEN_DRH: "En cours d'examen DRH",
    DemandeStatus.PRECISION_DEMANDEE: "À préciser (ce n'est pas un refus)",
    DemandeStatus.REFUSEE: "Refusée (définitive)",
    DemandeStatus.OFFRE_EN_PREPARATION: "Validée — offre en préparation",
}

DEMANDE_READ_ROLES: frozenset[UserRole] = frozenset(
    {
        UserRole.MANAGER,
        UserRole.DRH,
        UserRole.RECRUTEUR,
        UserRole.EVALUATEUR_INTERNE,
        UserRole.ADMIN,
    }
)


def compute_rank_weights(criteres: Sequence[CritereInput]) -> list[tuple[CritereInput, Decimal]]:
    """Valide les rangs `1..N` et calcule ou vérifie les poids sommant exactement à `100.00`.

    - Si aucun poids n'est fourni : poids proportionnels à `(N + 1 - r)`, arrondis au centième,
      le résidu étant ajusté sur les critères de plus forte priorité pour totaliser 100.00.
    - Si des poids sont fournis manuellement : tous doivent être renseignés et sommer à `100.00`.
    """
    if not criteres:
        raise DemandeValidationError(
            "Au moins un critère est requis.",
            code="CRITERES_REQUIRED",
            field="criteres",
        )

    ordered = sorted(criteres, key=lambda c: c.rang)
    expected_ranks = list(range(1, len(ordered) + 1))
    actual_ranks = [c.rang for c in ordered]
    if actual_ranks != expected_ranks:
        raise DemandeValidationError(
            f"Les rangs des critères doivent être uniques et continus de 1 à {len(ordered)}.",
            code="INVALID_CRITERIA_RANKS",
            field="criteres",
        )

    provided_flags = [c.poids is not None for c in ordered]
    if any(provided_flags) and not all(provided_flags):
        raise DemandeValidationError(
            "Fournissez soit tous les poids manuellement, soit aucun pour le calcul automatique.",
            code="PARTIAL_CRITERIA_WEIGHTS",
            field="criteres",
        )

    if all(provided_flags):
        total = Decimal("0.00")
        result: list[tuple[CritereInput, Decimal]] = []
        for crit in ordered:
            assert crit.poids is not None  # noqa: S101 — garanti par all(provided_flags)
            weight = crit.poids.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
            if weight <= Decimal("0.00") or weight > HUNDRED:
                raise DemandeValidationError(
                    "Chaque poids manuel doit être strictement compris entre 0 et 100.",
                    code="INVALID_CRITERION_WEIGHT",
                    field="criteres",
                )
            total += weight
            result.append((crit, weight))
        if total != HUNDRED:
            raise DemandeValidationError(
                f"La somme des poids manuels doit valoir exactement 100.00 (reçu : {total}).",
                code="RG_04_WEIGHT_SUM_INVALID",
                field="criteres",
            )
        return result

    # Formule automatique : (N + 1 - r) normalisé exactement à 100.00 (en centièmes entiers).
    count = len(ordered)
    raw_units = [count + 1 - crit.rang for crit in ordered]
    denom = sum(raw_units)
    total_cents = 10000

    floors: list[int] = []
    remainders: list[tuple[int, int, int]] = []
    for idx, unit in enumerate(raw_units):
        numerator = unit * total_cents
        floor_cents = numerator // denom
        remainder = numerator % denom
        floors.append(floor_cents)
        # Tie-break : priorité au rang le plus élevé (idx le plus petit).
        remainders.append((remainder, -idx, idx))

    missing_cents = total_cents - sum(floors)
    remainders.sort(reverse=True)
    for k in range(missing_cents):
        target_idx = remainders[k][2]
        floors[target_idx] += 1

    return [
        (crit, (Decimal(cents) / Decimal(100)).quantize(TWO_PLACES))
        for crit, cents in zip(ordered, floors, strict=True)
    ]


def _validate_fiche_input(
    payload: FicheVersionInput,
) -> list[tuple[CritereInput, Decimal]]:
    """Vérifie RG-01, RG-02, RG-03 et RG-04 avant toute persistance de version."""
    if payload.cause == DemandeCause.DEPART and (
        payload.poste_remplace is None or not payload.poste_remplace.strip()
    ):
        raise DemandeValidationError(
            "Le champ 'poste_remplace' est obligatoire lorsque la cause est 'depart' (RG-02).",
            code="RG_02_POSTE_REMPLACE_REQUIRED",
            field="poste_remplace",
        )

    total_lieux = sum(lieu.nb_postes for lieu in payload.lieux)
    if total_lieux != payload.nb_postes:
        raise DemandeValidationError(
            f"La somme des postes par lieu ({total_lieux}) doit égaler nb_postes "
            f"({payload.nb_postes}) (RG-03).",
            code="RG_03_LIEUX_SUM_MISMATCH",
            field="lieux",
        )

    has_indispensable = any(
        crit.categorie == CritereCategorie.INDISPENSABLE for crit in payload.criteres
    )
    if not has_indispensable:
        raise DemandeValidationError(
            "Au moins un critère INDISPENSABLE est obligatoire (RG-01).",
            code="RG_01_INDISPENSABLE_REQUIRED",
            field="criteres",
        )

    return compute_rank_weights(payload.criteres)


def _require_id(entity_id: int | None, label: str) -> int:
    if entity_id is None:
        raise RuntimeError(f"Identifiant manquant après persistance de '{label}'.")
    return entity_id


def _audit_actor(user: AuthenticatedUser) -> AuditActor:
    return AuditActor(user_id=user.id, role=user.role.value, email=user.email)


def _create_version_records(
    session: Session,
    *,
    demande_id: int,
    numero: int,
    payload: FicheVersionInput,
    weighted_criteres: Sequence[tuple[CritereInput, Decimal]],
    author_id: int,
    locked_at: Any | None = None,
) -> FicheVersion:
    version = FicheVersion(
        demande_id=demande_id,
        numero=numero,
        cause=payload.cause.value,
        poste_remplace=payload.poste_remplace.strip() if payload.poste_remplace else None,
        justification=payload.justification,
        intitule=payload.intitule,
        missions=payload.missions,
        responsabilites=payload.responsabilites,
        nb_postes=payload.nb_postes,
        lieux_json=[lieu.model_dump(mode="json") for lieu in payload.lieux],
        experience_min_mois=payload.experience_min_mois,
        langues_json=[lang.model_dump(mode="json") for lang in payload.langues],
        date_souhaitee=payload.date_souhaitee,
        type_contrat=payload.type_contrat,
        # Toujours insérer déverrouillé afin que le trigger sur `demande_criteria`
        # autorise l'insertion atomique des critères avant le verrouillage final.
        locked_at=None,
        author_id=author_id,
        created_at=utcnow(),
    )
    session.add(version)
    session.flush()
    version_id = _require_id(version.id, "fiche_version")

    for crit, weight in weighted_criteres:
        session.add(
            DemandeCritere(
                fiche_version_id=version_id,
                libelle=crit.libelle,
                competence_id=crit.competence_id,
                categorie=crit.categorie.value,
                rang=crit.rang,
                poids=weight,
                mode_verification=crit.mode_verification.value,
                description=crit.description,
            )
        )
    session.flush()
    if locked_at is not None:
        version.locked_at = locked_at
        session.add(version)
        session.flush()
    return version


def _to_critere_read(crit: DemandeCritere) -> DemandeCritereRead:
    return DemandeCritereRead(
        id=_require_id(crit.id, "demande_criteria"),
        fiche_version_id=crit.fiche_version_id,
        libelle=crit.libelle,
        competence_id=crit.competence_id,
        categorie=CritereCategorie(crit.categorie),
        rang=crit.rang,
        poids=Decimal(crit.poids).quantize(TWO_PLACES),
        mode_verification=ModeVerification(crit.mode_verification),
        description=crit.description,
    )


def _load_versions_read(session: Session, demande_id: int) -> list[FicheVersionRead]:
    versions = list(
        session.exec(
            select(FicheVersion)
            .where(FicheVersion.demande_id == demande_id)
            .order_by(col(FicheVersion.numero).asc())
        ).all()
    )
    version_ids = [_require_id(v.id, "fiche_version") for v in versions]
    crit_by_version: dict[int, list[DemandeCritereRead]] = defaultdict(list)
    if version_ids:
        criteres = session.exec(
            select(DemandeCritere)
            .where(col(DemandeCritere.fiche_version_id).in_(version_ids))
            .order_by(col(DemandeCritere.rang).asc())
        ).all()
        for crit in criteres:
            crit_by_version[crit.fiche_version_id].append(_to_critere_read(crit))

    result: list[FicheVersionRead] = []
    for version in versions:
        version_id = _require_id(version.id, "fiche_version")
        result.append(
            FicheVersionRead(
                id=version_id,
                demande_id=version.demande_id,
                numero=version.numero,
                cause=DemandeCause(version.cause),
                poste_remplace=version.poste_remplace,
                justification=version.justification,
                intitule=version.intitule,
                missions=version.missions,
                responsabilites=version.responsabilites,
                nb_postes=version.nb_postes,
                lieux_json=[LieuRepartition.model_validate(item) for item in version.lieux_json],
                experience_min_mois=version.experience_min_mois,
                langues_json=[LangueExigee.model_validate(item) for item in version.langues_json],
                date_souhaitee=version.date_souhaitee,
                type_contrat=version.type_contrat,
                locked_at=version.locked_at,
                author_id=version.author_id,
                created_at=version.created_at,
                criteres=crit_by_version.get(version_id, []),
            )
        )
    return result


def _load_precisions_read(session: Session, demande_id: int) -> list[DemandePrecisionRead]:
    rows = session.exec(
        select(DemandePrecision)
        .where(DemandePrecision.demande_id == demande_id)
        .order_by(col(DemandePrecision.created_at).asc(), col(DemandePrecision.id).asc())
    ).all()
    return [
        DemandePrecisionRead(
            id=_require_id(row.id, "demande_precision"),
            demande_id=row.demande_id,
            fiche_version_id=row.fiche_version_id,
            question=row.question,
            champ_vise=row.champ_vise,
            posee_par=row.posee_par,
            reponse=row.reponse,
            repondu_le=row.repondu_le,
            created_at=row.created_at,
        )
        for row in rows
    ]


def _to_detail_read(session: Session, demande: Demande) -> DemandeDetailRead:
    demande_id = _require_id(demande.id, "demande")
    statut = DemandeStatus(demande.statut)
    return DemandeDetailRead(
        id=demande_id,
        department_id=demande.department_id,
        manager_id=demande.manager_id,
        statut=statut,
        statut_libelle=STATUT_LABELS[statut],
        est_refusee=statut == DemandeStatus.REFUSEE,
        version_courante=demande.version_courante,
        created_at=demande.created_at,
        versions=_load_versions_read(session, demande_id),
        precisions=_load_precisions_read(session, demande_id),
    )


def _get_demande_for_read(
    session: Session,
    user: AuthenticatedUser,
    demande_id: int,
) -> Demande:
    if user.role not in DEMANDE_READ_ROLES:
        raise DemandeForbiddenError(
            "Votre rôle ne permet pas de consulter les demandes de recrutement.",
            code="ROLE_FORBIDDEN",
        )
    demande = session.get(Demande, demande_id)
    if demande is None:
        raise DemandeNotFoundError(f"Demande {demande_id} introuvable.")
    if user.role == UserRole.MANAGER and demande.manager_id != user.id:
        # RG-31 : objet hors périmètre -> 404.
        raise DemandeNotFoundError(f"Demande {demande_id} introuvable.")
    return demande


def _get_demande_locked_for_manager(
    session: Session,
    user: AuthenticatedUser,
    demande_id: int,
) -> Demande:
    if user.role != UserRole.MANAGER:
        raise DemandeForbiddenError(
            "Seul le manager demandeur peut effectuer cette action.",
            code="MANAGER_ROLE_REQUIRED",
        )
    demande = session.exec(
        select(Demande).where(Demande.id == demande_id).with_for_update()
    ).first()
    if demande is None or demande.manager_id != user.id:
        raise DemandeNotFoundError(f"Demande {demande_id} introuvable.")
    return demande


def _get_current_version_locked(session: Session, demande: Demande) -> FicheVersion:
    demande_id = _require_id(demande.id, "demande")
    version = session.exec(
        select(FicheVersion)
        .where(
            FicheVersion.demande_id == demande_id,
            FicheVersion.numero == demande.version_courante,
        )
        .with_for_update()
    ).first()
    if version is None:
        raise RuntimeError(
            f"Version courante {demande.version_courante} introuvable pour demande {demande_id}."
        )
    return version


def create_demande(
    session: Session,
    user: AuthenticatedUser,
    payload: DemandeCreate,
) -> DemandeDetailRead:
    if user.role != UserRole.MANAGER:
        raise DemandeForbiddenError(
            "Seul un manager peut créer une demande de recrutement.",
            code="MANAGER_ROLE_REQUIRED",
        )

    weighted_criteres = _validate_fiche_input(payload)
    initial_status = (
        DemandeStatus.EN_EXAMEN_DRH if payload.soumettre_immediatement else DemandeStatus.BROUILLON
    )

    try:
        demande = Demande(
            department_id=payload.department_id,
            manager_id=user.id,
            statut=initial_status.value,
            version_courante=1,
            created_at=utcnow(),
        )
        session.add(demande)
        session.flush()
        demande_id = _require_id(demande.id, "demande")

        version = _create_version_records(
            session,
            demande_id=demande_id,
            numero=1,
            payload=payload,
            weighted_criteres=weighted_criteres,
            author_id=user.id,
        )
        version_id = _require_id(version.id, "fiche_version")

        record_audit_event(
            session,
            action="demande.creer",
            entity_type="demande",
            entity_id=demande_id,
            actor=_audit_actor(user),
            old_status=None,
            new_status=initial_status.value,
            demande_id=demande_id,
            fiche_version_id=version_id,
            metadata={
                "numero_version": 1,
                "nb_postes": payload.nb_postes,
                "nb_criteres": len(weighted_criteres),
                "soumise_immediatement": payload.soumettre_immediatement,
            },
        )
        session.commit()
    except Exception:
        session.rollback()
        raise

    return _to_detail_read(session, demande)


def list_demandes(
    session: Session,
    user: AuthenticatedUser,
    *,
    department_id: int | None = None,
    statut: DemandeStatus | None = None,
    limit: int = 50,
    offset: int = 0,
) -> DemandeListRead:
    if user.role not in DEMANDE_READ_ROLES:
        raise DemandeForbiddenError(
            "Votre rôle ne permet pas de consulter les demandes de recrutement.",
            code="ROLE_FORBIDDEN",
        )

    conditions: list[Any] = []
    if user.role == UserRole.MANAGER:
        conditions.append(col(Demande.manager_id) == user.id)
    if department_id is not None:
        conditions.append(col(Demande.department_id) == department_id)
    if statut is not None:
        conditions.append(col(Demande.statut) == statut.value)

    total = int(session.exec(select(func.count()).select_from(Demande).where(*conditions)).one())

    demandes = list(
        session.exec(
            select(Demande)
            .where(*conditions)
            .order_by(col(Demande.created_at).desc(), col(Demande.id).desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )

    demande_ids = [_require_id(d.id, "demande") for d in demandes]
    current_meta: dict[tuple[int, int], tuple[str, int]] = {}
    if demande_ids:
        versions = session.exec(
            select(FicheVersion).where(col(FicheVersion.demande_id).in_(demande_ids))
        ).all()
        for version in versions:
            current_meta[(version.demande_id, version.numero)] = (
                version.intitule,
                version.nb_postes,
            )

    items: list[DemandeSummaryRead] = []
    for demande in demandes:
        demande_id = _require_id(demande.id, "demande")
        dem_statut = DemandeStatus(demande.statut)
        intitule, nb_postes = current_meta.get((demande_id, demande.version_courante), ("", 0))
        items.append(
            DemandeSummaryRead(
                id=demande_id,
                department_id=demande.department_id,
                manager_id=demande.manager_id,
                statut=dem_statut,
                statut_libelle=STATUT_LABELS[dem_statut],
                est_refusee=dem_statut == DemandeStatus.REFUSEE,
                version_courante=demande.version_courante,
                intitule_courant=intitule,
                nb_postes_courant=nb_postes,
                created_at=demande.created_at,
            )
        )

    return DemandeListRead(items=items, total=total, limit=limit, offset=offset)


def get_demande_detail(
    session: Session,
    user: AuthenticatedUser,
    demande_id: int,
) -> DemandeDetailRead:
    demande = _get_demande_for_read(session, user, demande_id)
    return _to_detail_read(session, demande)


def list_demande_versions(
    session: Session,
    user: AuthenticatedUser,
    demande_id: int,
) -> list[FicheVersionRead]:
    demande = _get_demande_for_read(session, user, demande_id)
    return _load_versions_read(session, _require_id(demande.id, "demande"))


def soumettre_demande(
    session: Session,
    user: AuthenticatedUser,
    demande_id: int,
) -> DemandeDetailRead:
    """Transition `BROUILLON` → `EN_EXAMEN_DRH` (contrôle RG-01..RG-04)."""
    try:
        demande = _get_demande_locked_for_manager(session, user, demande_id)
        if demande.statut != DemandeStatus.BROUILLON.value:
            raise DemandeConflictError(
                f"Impossible de soumettre une demande en statut '{demande.statut}'.",
                code="INVALID_DEMANDE_TRANSITION",
            )

        version = _get_current_version_locked(session, demande)
        version_id = _require_id(version.id, "fiche_version")
        criteres = list(
            session.exec(
                select(DemandeCritere).where(DemandeCritere.fiche_version_id == version_id)
            ).all()
        )
        if not any(c.categorie == CritereCategorie.INDISPENSABLE.value for c in criteres):
            raise DemandeValidationError(
                "Au moins un critère INDISPENSABLE est requis pour soumettre (RG-01).",
                code="RG_01_INDISPENSABLE_REQUIRED",
                field="criteres",
            )
        weight_sum = sum((Decimal(c.poids) for c in criteres), Decimal("0.00"))
        if weight_sum != HUNDRED:
            raise DemandeValidationError(
                f"La somme des poids doit valoir 100.00 (actuel : {weight_sum}).",
                code="RG_04_WEIGHT_SUM_INVALID",
                field="criteres",
            )

        old_status = demande.statut
        demande.statut = DemandeStatus.EN_EXAMEN_DRH.value
        session.add(demande)
        session.flush()

        record_audit_event(
            session,
            action="demande.soumettre",
            entity_type="demande",
            entity_id=demande_id,
            actor=_audit_actor(user),
            old_status=old_status,
            new_status=demande.statut,
            demande_id=demande_id,
            fiche_version_id=version_id,
            metadata={"numero_version": version.numero},
        )
        session.commit()
    except Exception:
        session.rollback()
        raise

    return _to_detail_read(session, demande)


def examiner_demande(
    session: Session,
    user: AuthenticatedUser,
    demande_id: int,
    payload: ExaminerDemandeRequest,
) -> DemandeDetailRead:
    """Examen DRH : VALIDER (fige vN avec locked_at), PRECISION_DEMANDEE (≠ refus) ou REFUSER."""
    if user.role != UserRole.DRH:
        raise DemandeForbiddenError(
            "Seule la DRH peut valider, refuser ou demander des précisions (RG-07).",
            code="RG_07_DRH_REQUIRED",
        )

    cleaned_motif = payload.motif.strip() if payload.motif else None
    if payload.decision == ExamenDecision.PRECISION_DEMANDEE and not payload.questions:
        raise DemandeValidationError(
            "Une demande de précision doit contenir au moins une question ciblée (RG-08).",
            code="RG_08_QUESTIONS_REQUIRED",
            field="questions",
        )
    if payload.decision == ExamenDecision.REFUSER and not cleaned_motif:
        raise DemandeValidationError(
            "Un motif est obligatoire pour refuser une demande (RG-09).",
            code="RG_09_MOTIF_REQUIRED",
            field="motif",
        )

    try:
        demande = session.exec(
            select(Demande).where(Demande.id == demande_id).with_for_update()
        ).first()
        if demande is None:
            raise DemandeNotFoundError(f"Demande {demande_id} introuvable.")

        if demande.statut != DemandeStatus.EN_EXAMEN_DRH.value:
            raise DemandeConflictError(
                f"Impossible d'examiner une demande en statut '{demande.statut}'.",
                code="INVALID_DEMANDE_TRANSITION",
            )

        version = _get_current_version_locked(session, demande)
        version_id = _require_id(version.id, "fiche_version")
        old_status = demande.statut
        now = utcnow()

        if payload.decision == ExamenDecision.VALIDER:
            version.locked_at = now
            session.add(version)
            demande.statut = DemandeStatus.OFFRE_EN_PREPARATION.value
            action = "demande.valider"
            metadata: dict[str, Any] = {"numero_version": version.numero, "locked": True}
        elif payload.decision == ExamenDecision.PRECISION_DEMANDEE:
            demande.statut = DemandeStatus.PRECISION_DEMANDEE.value
            for q in payload.questions:
                session.add(
                    DemandePrecision(
                        demande_id=demande_id,
                        fiche_version_id=version_id,
                        question=q.question,
                        champ_vise=q.champ_vise,
                        posee_par=user.id,
                        created_at=now,
                    )
                )
            action = "demande.demander_precision"
            metadata = {
                "numero_version": version.numero,
                "nb_questions": len(payload.questions),
                "est_refus": False,
            }
        else:
            demande.statut = DemandeStatus.REFUSEE.value
            action = "demande.refuser"
            metadata = {"numero_version": version.numero, "est_refus": True}

        session.add(demande)
        session.flush()

        record_audit_event(
            session,
            action=action,
            entity_type="demande",
            entity_id=demande_id,
            actor=_audit_actor(user),
            old_status=old_status,
            new_status=demande.statut,
            motif=cleaned_motif,
            demande_id=demande_id,
            fiche_version_id=version_id,
            metadata=metadata,
        )
        session.commit()
    except Exception:
        session.rollback()
        raise

    return _to_detail_read(session, demande)


def repondre_precisions(
    session: Session,
    user: AuthenticatedUser,
    demande_id: int,
    payload: RepondrePrecisionsRequest,
) -> DemandeDetailRead:
    """Répond aux questions DRH et crée une nouvelle version sans écraser la précédente."""
    weighted_criteres = _validate_fiche_input(payload.nouvelle_version)

    try:
        demande = _get_demande_locked_for_manager(session, user, demande_id)
        if demande.statut != DemandeStatus.PRECISION_DEMANDEE.value:
            raise DemandeConflictError(
                f"Impossible de répondre aux précisions en statut '{demande.statut}'.",
                code="INVALID_DEMANDE_TRANSITION",
            )

        now = utcnow()
        old_version = _get_current_version_locked(session, demande)
        if old_version.locked_at is None:
            # Fige la version questionnée afin que son historique reste strictement intact.
            old_version.locked_at = now
            session.add(old_version)
            session.flush()

        if payload.reponses:
            precision_rows = {
                _require_id(row.id, "demande_precision"): row
                for row in session.exec(
                    select(DemandePrecision).where(DemandePrecision.demande_id == demande_id)
                ).all()
            }
            for item in payload.reponses:
                target = precision_rows.get(item.precision_id)
                if target is None:
                    raise DemandeValidationError(
                        f"Question de précision {item.precision_id} introuvable sur cette demande.",
                        code="PRECISION_NOT_FOUND",
                        field="reponses",
                    )
                target.reponse = item.reponse
                target.repondu_le = now
                session.add(target)

        next_numero = demande.version_courante + 1
        new_version = _create_version_records(
            session,
            demande_id=demande_id,
            numero=next_numero,
            payload=payload.nouvelle_version,
            weighted_criteres=weighted_criteres,
            author_id=user.id,
        )
        new_version_id = _require_id(new_version.id, "fiche_version")

        old_status = demande.statut
        demande.version_courante = next_numero
        demande.statut = DemandeStatus.EN_EXAMEN_DRH.value
        session.add(demande)
        session.flush()

        record_audit_event(
            session,
            action="demande.repondre_precisions",
            entity_type="demande",
            entity_id=demande_id,
            actor=_audit_actor(user),
            old_status=old_status,
            new_status=demande.statut,
            demande_id=demande_id,
            fiche_version_id=new_version_id,
            metadata={
                "ancienne_version": old_version.numero,
                "nouvelle_version": next_numero,
                "nb_reponses": len(payload.reponses),
            },
        )
        session.commit()
    except Exception:
        session.rollback()
        raise

    return _to_detail_read(session, demande)


def create_new_version_post_validation(
    session: Session,
    user: AuthenticatedUser,
    demande_id: int,
    payload: NewVersionRequest,
) -> DemandeDetailRead:
    """Crée une version `v2`, `v3`… immuable après validation sans modifier `v1`."""
    if user.role not in {UserRole.MANAGER, UserRole.DRH}:
        raise DemandeForbiddenError(
            "Seuls le manager demandeur ou la DRH peuvent créer une nouvelle version.",
            code="FORBIDDEN",
        )

    weighted_criteres = _validate_fiche_input(payload)

    try:
        demande = session.exec(
            select(Demande).where(Demande.id == demande_id).with_for_update()
        ).first()
        if demande is None:
            raise DemandeNotFoundError(f"Demande {demande_id} introuvable.")
        if user.role == UserRole.MANAGER and demande.manager_id != user.id:
            raise DemandeNotFoundError(f"Demande {demande_id} introuvable.")
        if demande.statut != DemandeStatus.OFFRE_EN_PREPARATION.value:
            raise DemandeConflictError(
                "Une nouvelle version post-validation ne peut être créée qu'après validation DRH.",
                code="DEMANDE_NOT_VALIDATED",
            )

        now = utcnow()
        previous_version = _get_current_version_locked(session, demande)
        next_numero = demande.version_courante + 1
        new_version = _create_version_records(
            session,
            demande_id=demande_id,
            numero=next_numero,
            payload=payload,
            weighted_criteres=weighted_criteres,
            author_id=user.id,
            locked_at=now,
        )
        new_version_id = _require_id(new_version.id, "fiche_version")

        demande.version_courante = next_numero
        session.add(demande)
        session.flush()

        record_audit_event(
            session,
            action="demande.nouvelle_version",
            entity_type="fiche_version",
            entity_id=new_version_id,
            actor=_audit_actor(user),
            old_status=demande.statut,
            new_status=demande.statut,
            motif=payload.motif_modification,
            demande_id=demande_id,
            fiche_version_id=new_version_id,
            metadata={
                "ancienne_version": previous_version.numero,
                "nouvelle_version": next_numero,
            },
        )
        session.commit()
    except Exception:
        session.rollback()
        raise

    return _to_detail_read(session, demande)


# ---------------------------------------------------------------------------
# Helpers inter-modules en lecture seule (consommés par offres / audit / IA)
# ---------------------------------------------------------------------------


def get_demande_snapshot(session: Session, demande_id: int) -> DemandeDetailRead | None:
    """Retourne le détail complet d'une demande pour contrôle inter-modules (sans import ORM)."""
    demande = session.get(Demande, demande_id)
    if demande is None:
        return None
    return _to_detail_read(session, demande)


def get_fiche_version_criteres(
    session: Session,
    fiche_version_id: int,
    *,
    evaluable: bool | None = None,
) -> list[DemandeCritereRead]:
    """Retourne les critères ordonnés d'une `fiche_version_id`, filtrables par évaluabilité."""
    stmt = select(DemandeCritere).where(DemandeCritere.fiche_version_id == fiche_version_id)
    if evaluable is True:
        stmt = stmt.where(col(DemandeCritere.mode_verification) != ModeVerification.CV.value)
    elif evaluable is False:
        stmt = stmt.where(col(DemandeCritere.mode_verification) == ModeVerification.CV.value)

    rows = session.exec(stmt.order_by(col(DemandeCritere.rang).asc())).all()
    return [_to_critere_read(row) for row in rows]


def list_manager_demande_ids(session: Session, manager_id: int) -> list[int]:
    """Retourne les identifiants de demandes appartenant au manager (scope ABAC)."""
    rows = session.exec(select(Demande.id).where(Demande.manager_id == manager_id)).all()
    return [row for row in rows if row is not None]


def list_demande_ids_by_department(session: Session, department_id: int) -> list[int]:
    """Retourne les identifiants de demandes rattachées à un département."""
    rows = session.exec(select(Demande.id).where(Demande.department_id == department_id)).all()
    return [row for row in rows if row is not None]


def map_demande_departments(session: Session, demande_ids: Sequence[int]) -> dict[int, int]:
    """Associe chaque `demande_id` à son `department_id` en une seule requête."""
    if not demande_ids:
        return {}
    rows = session.exec(
        select(Demande.id, Demande.department_id).where(col(Demande.id).in_(demande_ids))
    ).all()
    return {demande_id: dept_id for demande_id, dept_id in rows if demande_id is not None}


def filter_non_refused_demande_ids(session: Session, demande_ids: Sequence[int]) -> set[int]:
    """Retourne les identifiants de demandes dont le statut n'est pas `REFUSEE` (ABAC)."""
    if not demande_ids:
        return set()
    rows = session.exec(
        select(Demande.id).where(
            col(Demande.id).in_(demande_ids),
            col(Demande.statut) != DemandeStatus.REFUSEE.value,
        )
    ).all()
    return {row for row in rows if row is not None}


def get_criteres_competence_map(
    session: Session,
    critere_ids: Sequence[int],
) -> dict[int, int | None]:
    """Associe chaque `demande_criteria.id` à son `competence_id` en une seule requête (RG-19)."""
    unique_ids = sorted(set(critere_ids))
    if not unique_ids:
        return {}
    rows = session.exec(
        select(DemandeCritere.id, DemandeCritere.competence_id).where(
            col(DemandeCritere.id).in_(unique_ids)
        )
    ).all()
    return {crit_id: comp_id for crit_id, comp_id in rows if crit_id is not None}


def get_fiche_version_numero_map(
    session: Session,
    fiche_version_ids: Sequence[int],
) -> dict[int, int]:
    """Associe chaque `fiche_versions.id` à son numéro de version (v1, v2…) en une requête."""
    unique_ids = sorted(set(fiche_version_ids))
    if not unique_ids:
        return {}
    rows = session.exec(
        select(FicheVersion.id, FicheVersion.numero).where(col(FicheVersion.id).in_(unique_ids))
    ).all()
    return {fv_id: int(numero) for fv_id, numero in rows if fv_id is not None}


def get_fiche_version_intitule(session: Session, fiche_version_id: int) -> str | None:
    """Retourne l'intitulé d'une `fiche_version` (utilisé en repli pour les titres d'offre)."""
    row = session.exec(
        select(FicheVersion.intitule).where(FicheVersion.id == fiche_version_id)
    ).first()
    return str(row) if row is not None else None
