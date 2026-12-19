"""
Configuration settings for AMIGO backend.
Reads from environment variables; all values have safe defaults for mock/dev mode.
"""

import os
import secrets
from typing import List
from pydantic import BaseModel


def _parse_bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _parse_csv(value: str, default: List[str]) -> List[str]:
    if not value or not value.strip():
        return list(default)
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseModel):
    """Application configuration settings."""

    # ------------------------------------------------------------------ App
    app_env: str = os.getenv("APP_ENV", "development")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    db_path: str = os.getenv("DB_PATH", "data/amigo.db")
    cors_origins: List[str] = _parse_csv(
        os.getenv("CORS_ORIGINS", ""),
        [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
    )
    max_request_body_bytes: int = int(os.getenv("MAX_REQUEST_BODY_BYTES", str(2 * 1024 * 1024)))
    rate_limit_enabled: bool = _parse_bool(os.getenv("RATE_LIMIT_ENABLED", "false"))
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "120"))

    # ------------------------------------------------------------- Security
    # Auth is opt-in by default so official PS8/PS2 unauthenticated evaluations
    # continue to work; enable AUTH_ENABLED=true in multi-user deployments.
    auth_enabled: bool = _parse_bool(os.getenv("AUTH_ENABLED", "false"))
    secret_key: str = os.getenv("SECRET_KEY") or secrets.token_urlsafe(48)
    token_ttl_minutes: int = int(os.getenv("TOKEN_TTL_MINUTES", "480"))

    # ------------------------------------------------------------------ LLM
    llm_provider: str = os.getenv("LLM_PROVIDER", "mock")
    local_model: str = os.getenv("LOCAL_MODEL", "qwen3:4b")
    local_base_url: str = os.getenv("LOCAL_BASE_URL", "http://localhost:11434")
    llm_timeout: float = float(os.getenv("LLM_TIMEOUT", "180.0"))
    llm_max_retries: int = int(os.getenv("LLM_MAX_RETRIES", "3"))

    # ------------------------------------------------------------ Embeddings
    embedding_provider: str = os.getenv("EMBEDDING_PROVIDER", "mock")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "nomic-embed-text:latest")
    embedding_dimension: int = int(os.getenv("EMBEDDING_DIMENSION", "768"))
    embedding_timeout: float = float(os.getenv("EMBEDDING_TIMEOUT", "60.0"))

    # -------------------------------------------------------- Quality gates
    duplicate_threshold: float = float(os.getenv("DUPLICATE_THRESHOLD", "0.85"))
    equivalence_tolerance: float = float(os.getenv("EQUIVALENCE_TOLERANCE", "0.25"))
    max_regeneration_attempts: int = int(os.getenv("MAX_REGENERATION_ATTEMPTS", "12"))


settings = Settings()
