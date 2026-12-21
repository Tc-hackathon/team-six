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
    get_canaux_historique,
    get_offre_audit_context,
    get_offre_criteres,
    list_active_offre_ids,
    list_cabinets,
    list_recruteur_offre_ids,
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
    "OffreStatus",
    "StrategieStatus",
    "StrategieValidationDecision",
    "TypePieceRequise",
    "get_canaux_historique",
    "get_offre_audit_context",
    "get_offre_criteres",
    "list_active_offre_ids",
    "list_cabinets",
    "list_recruteur_offre_ids",
    "validate_strategy_payload",
]
