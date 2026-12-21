"""Configuration de l'application, lue depuis l'environnement puis le `.env` racine."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# src/recrutement_api/core/config.py -> racine du dépôt (le .env est partagé avec docker compose).
ROOT_ENV_FILE = Path(__file__).resolve().parents[5] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV_FILE, extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Sécurité JWT (partagée avec le socle auth BE-01 ; obligatoire en production)
    jwt_secret: str | None = None
    jwt_algorithm: str = "HS256"

    # Configuration LLM & Embeddings (fournisseur OpenAI ou compatible : OpenRouter, Groq, Gemini…)
    llm_provider: Literal["openai", "openai_compatible"] = "openai_compatible"
    llm_api_key: str | None = None
    llm_base_url: str | None = None
    llm_fast_model: str = "gpt-4o-mini"
    llm_smart_model: str = "gpt-4o"
    llm_embedding_model: str = "text-embedding-3-small"
    llm_temperature: float = 0.0
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 1

    # Checkpointer LangGraph (memory par défaut, interchangeable avec postgres)
    assistant_checkpointer: Literal["memory"] = "memory"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
