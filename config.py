"""Centralized environment-based configuration for CareerTrack."""

from __future__ import annotations

import logging
import os
import secrets
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("careertrack.config")

_DEV_FALLBACK_SECRET = secrets.token_urlsafe(48)


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_list(value: str | None, default: list[str]) -> list[str]:
    if not value or not value.strip():
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


def _normalize_database_url(url: str) -> str:
    """Normalize Heroku/Render/Neon Postgres URLs for SQLAlchemy 2.0 & 2.1 with psycopg2."""
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


class Settings:
    """Application settings loaded from environment variables."""

    def __init__(self) -> None:
        self.APP_NAME: str = os.getenv("APP_NAME", "CareerTrack")
        self.APP_VERSION: str = "2.0.0"
        self.ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development").strip().lower()
        self.IS_PRODUCTION: bool = self.ENVIRONMENT in {"production", "prod"}
        self.DEBUG: bool = _parse_bool(os.getenv("DEBUG"), default=False) and not self.IS_PRODUCTION

        raw_db_url = os.getenv("DATABASE_URL", "sqlite:///./job_tracker.db").strip()
        self.DATABASE_URL: str = _normalize_database_url(raw_db_url)

        env_secret = os.getenv("SECRET_KEY", "").strip()
        if not env_secret or env_secret == "replace-with-a-long-random-secret-key":
            if self.IS_PRODUCTION:
                raise RuntimeError(
                    "SECRET_KEY environment variable must be set to a strong random value in production."
                )
            env_secret = "dev-careertrack-secret-key-" + _DEV_FALLBACK_SECRET[:24]
            logger.warning(
                "SECRET_KEY not set; using an ephemeral development secret. Set SECRET_KEY in .env for persistent sessions."
            )
        self.SECRET_KEY: str = env_secret

        self.CSRF_SECRET: str = os.getenv("CSRF_SECRET", "").strip() or (self.SECRET_KEY + ":csrf")
        self.ALGORITHM: str = "HS256"
        self.ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
            os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
        )
        self.SESSION_COOKIE_NAME: str = "careertrack_session"
        self.CSRF_COOKIE_NAME: str = "careertrack_csrf"
        self.COOKIE_SECURE: bool = _parse_bool(
            os.getenv("COOKIE_SECURE"),
            default=self.IS_PRODUCTION,
        )
        self.COOKIE_SAMESITE: str = os.getenv("COOKIE_SAMESITE", "lax").strip().lower()

        self.CORS_ORIGINS: list[str] = _parse_list(
            os.getenv("CORS_ORIGINS"),
            default=["http://127.0.0.1:8000", "http://localhost:8000"],
        )

        self.MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "5"))
        self.MAX_UPLOAD_BYTES: int = self.MAX_UPLOAD_MB * 1024 * 1024
        self.UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "./uploads")

        self.RATE_LIMIT_AUTH_MAX: int = int(os.getenv("RATE_LIMIT_AUTH_MAX", "20"))
        self.RATE_LIMIT_AUTH_WINDOW_SECONDS: int = int(
            os.getenv("RATE_LIMIT_AUTH_WINDOW_SECONDS", "60")
        )

        self.LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
