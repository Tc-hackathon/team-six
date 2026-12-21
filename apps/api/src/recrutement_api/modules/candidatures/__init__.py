"""Candidatures rattachées aux offres, pipeline Kanban et présélection."""

from recrutement_api.modules.candidatures.models import CanalSource
from recrutement_api.modules.candidatures.service import (
    ChannelCandidatureStats,
    get_channel_candidature_stats,
)

__all__ = [
    "CanalSource",
    "ChannelCandidatureStats",
    "get_channel_candidature_stats",
]
