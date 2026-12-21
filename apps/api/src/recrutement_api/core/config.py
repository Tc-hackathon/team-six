"""Configuration de l'application, lue depuis l'environnement puis le `.env` racine."""

import logging
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# src/recrutement_api/core/config.py -> racine du dépôt (le .env est partagé avec docker compose).
ROOT_ENV_FILE = Path(__file__).resolve().parents[5] / ".env"

MIN_JWT_SECRET_LENGTH = 32
logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV_FILE, extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    documents_storage_dir: str = "./storage/documents"

    # Authentification JWT & mode démo (BE-01)
    jwt_secret: str = ""
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=15, gt=0, le=60)
    jwt_refresh_token_expire_days: int = Field(default=7, gt=0, le=30)
    cookie_secure: bool = True
    demo_mode: bool = False

    # CORS (liste d'origines séparées par des virgules ; wildcard interdit avec credentials)
    cors_origins: str = "http://localhost:5173"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def _validate_security_settings(self) -> "Settings":
        if "*" in self.cors_origins_list:
            raise ValueError("CORS_ORIGINS ne doit pas contenir '*' lorsque credentials est actif.")

        if self.is_production and self.demo_mode:
            raise ValueError("DEMO_MODE ne peut pas être activé en production.")

        if not self.jwt_secret:
            if self.is_production:
                raise ValueError("JWT_SECRET est obligatoire en production.")
            # Secret éphémère par processus pour dev/test (aucun secret codé en dur).
            self.jwt_secret = secrets.token_urlsafe(48)
            logger.warning(
                "JWT_SECRET absent : secret éphémère généré pour l'environnement '%s'.",
                self.app_env,
            )
        elif self.is_production and len(self.jwt_secret) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET doit contenir au moins {MIN_JWT_SECRET_LENGTH} caractères."
            )

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
