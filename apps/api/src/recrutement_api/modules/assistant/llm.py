"""Client LLM & Embeddings centralisé du module assistant.

Règles d'architecture (architecture-agentique.md & cahier_des_charges_solution.md) :
- Deux niveaux de modèles : `fast` (routeur A0, extraction) et `smart` (agents A3/A7, synthèse A8).
- Zéro trace externe : LangSmith est explicitement désactivé au démarrage de chaque client afin
  qu'aucun CV ni aucune donnée personnelle de candidat ne quitte l'infrastructure Doxa.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
from typing import Literal

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from pydantic import SecretStr

from recrutement_api.core.config import Settings, get_settings

LLMTier = Literal["fast", "smart"]
LOCAL_HASH_EMBEDDING_DIMENSION = 1536
_LOCAL_EMBEDDING_MODELS: frozenset[str] = frozenset({"local", "local_hash", "hash"})
_WORD_RE = re.compile(r"[a-zA-Z0-9À-ÿ]{2,}")


class LocalHashEmbeddings(Embeddings):
    """Embedder local déterministe (1536 dims) aligné sur l'indexation `seed_demo.py`.

    Permet d'exécuter le RAG hybride (`pgvector` + FTS français + RRF) sur une passerelle
    LLM qui n'expose pas de modèle `/v1/embeddings` (ex. passerelle chat-only AIGrid).
    """

    def __init__(self, dimension: int = LOCAL_HASH_EMBEDDING_DIMENSION) -> None:
        self._dimension = dimension

    def _embed(self, text_value: str) -> list[float]:
        vector = [0.0] * self._dimension
        tokens = _WORD_RE.findall(text_value.lower())
        if not tokens:
            vector[0] = 1.0
            return vector
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self._dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vector[idx] += sign
        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0.0:
            vector[0] = 1.0
            return vector
        return [round(v / norm, 6) for v in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(item) for item in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


_EXTERNAL_TRACING_ENV_VARS: tuple[str, ...] = (
    "LANGSMITH_TRACING",
    "LANGCHAIN_TRACING_V2",
    "LANGCHAIN_TRACING",
)


class LLMConfigurationError(RuntimeError):
    """Levée lorsque la configuration LLM requise (ex. LLM_API_KEY) est absente."""


def disable_external_tracing() -> None:
    """Force la désactivation de toute télémétrie externe LangSmith/LangChain."""
    for env_var in _EXTERNAL_TRACING_ENV_VARS:
        os.environ[env_var] = "false"
    os.environ.pop("LANGSMITH_API_KEY", None)
    os.environ.pop("LANGCHAIN_API_KEY", None)


def resolve_model_name(tier: LLMTier, settings: Settings | None = None) -> str:
    """Retourne le nom du modèle associé au palier (`fast` ou `smart`)."""
    active_settings = settings or get_settings()
    if tier == "fast":
        return active_settings.llm_fast_model
    return active_settings.llm_smart_model


def get_llm(
    tier: LLMTier = "fast",
    *,
    temperature: float | None = None,
    settings: Settings | None = None,
) -> BaseChatModel:
    """Instancie le client ChatModel centralisé pour le palier demandé (`fast` ou `smart`)."""
    disable_external_tracing()
    active_settings = settings or get_settings()

    if not active_settings.llm_api_key or not active_settings.llm_api_key.strip():
        raise LLMConfigurationError(
            "LLM_API_KEY est absente de l'environnement. "
            "Configurez LLM_API_KEY (et LLM_BASE_URL si fournisseur compatible OpenAI) dans .env."
        )

    model_name = resolve_model_name(tier, active_settings)
    chosen_temp = active_settings.llm_temperature if temperature is None else temperature

    return ChatOpenAI(
        model=model_name,
        api_key=SecretStr(active_settings.llm_api_key),
        base_url=active_settings.llm_base_url or None,
        temperature=chosen_temp,
        timeout=active_settings.llm_timeout_seconds,
        max_retries=active_settings.llm_max_retries,
    )


def get_embeddings(*, settings: Settings | None = None) -> Embeddings:
    """Instancie le client d'embeddings centralisé utilisé par l'indexation et le RAG pgvector."""
    disable_external_tracing()
    active_settings = settings or get_settings()

    if active_settings.llm_embedding_model.strip().lower() in _LOCAL_EMBEDDING_MODELS:
        return LocalHashEmbeddings()

    if not active_settings.llm_api_key or not active_settings.llm_api_key.strip():
        raise LLMConfigurationError(
            "LLM_API_KEY est absente de l'environnement pour générer les embeddings."
        )

    return OpenAIEmbeddings(
        model=active_settings.llm_embedding_model,
        openai_api_key=SecretStr(active_settings.llm_api_key),
        openai_api_base=active_settings.llm_base_url or None,
        request_timeout=active_settings.llm_timeout_seconds,
        max_retries=active_settings.llm_max_retries,
    )
