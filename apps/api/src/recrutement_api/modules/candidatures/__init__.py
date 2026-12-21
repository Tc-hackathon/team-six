"""Candidatures rattachées aux offres, pipeline Kanban et présélection."""

from recrutement_api.modules.candidatures.models import CanalSource, StatutCandidature
from recrutement_api.modules.candidatures.service import (
    CandidatureAccessSnapshot,
    ChannelCandidatureStats,
    get_candidature_access_snapshot,
    get_channel_candidature_stats,
    list_candidature_ids_by_scope,
)

__all__ = [
    "CanalSource",
    "CandidatureAccessSnapshot",
    "ChannelCandidatureStats",
    "StatutCandidature",
    "get_candidature_access_snapshot",
    "get_channel_candidature_stats",
    "list_candidature_ids_by_scope",
]
