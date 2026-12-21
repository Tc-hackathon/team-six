"""Offres d'emploi internes, versioning immuable et stratégie de diffusion multi-canaux."""

from recrutement_api.modules.offres.models import (
    CanalDiffusion,
    OffreStatus,
    StrategieStatus,
    TypePieceRequise,
)
from recrutement_api.modules.offres.schemas import (
    CabinetListRead,
    CabinetRead,
    CanauxHistoriqueRead,
    DiffusionStrategyRead,
    OffreCriteresRead,
    OffreDetailRead,
    OffreListRead,
    StrategieValidationDecision,
)
from recrutement_api.modules.offres.service import (
    OffreNotificationInfo,
    get_canaux_historique,
    get_offre_audit_context,
    get_offre_criteres,
    get_offre_current_version_id,
    get_offre_notification_info,
    list_active_offre_ids,
    list_cabinets,
    list_offre_ids_by_demande_ids,
    list_recruteur_offre_ids,
    resolve_grille_version_id,
    validate_strategy_payload,
)

__all__ = [
    "CabinetListRead",
    "CabinetRead",
    "CanalDiffusion",
    "CanauxHistoriqueRead",
    "DiffusionStrategyRead",
    "OffreCriteresRead",
    "OffreDetailRead",
    "OffreListRead",
    "OffreNotificationInfo",
    "OffreStatus",
    "StrategieStatus",
    "StrategieValidationDecision",
    "TypePieceRequise",
    "get_canaux_historique",
    "get_offre_audit_context",
    "get_offre_criteres",
    "get_offre_current_version_id",
    "get_offre_notification_info",
    "list_active_offre_ids",
    "list_cabinets",
    "list_offre_ids_by_demande_ids",
    "list_recruteur_offre_ids",
    "resolve_grille_version_id",
    "validate_strategy_payload",
]
