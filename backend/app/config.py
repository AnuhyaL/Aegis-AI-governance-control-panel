"""Application settings.

Everything is read from environment variables (or a .env file in the backend
directory). The defaults are chosen so that `uvicorn app.main:app` works on a
clean machine with no API keys and no database server: SQLite on disk, and the
LLM layer running in mock mode.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Core ------------------------------------------------------------
    app_name: str = "Aegis"
    environment: str = "development"

    # SQLite by default so the project runs with zero setup.
    # For Postgres: postgresql+psycopg://aegis:aegis@localhost:5432/aegis
    database_url: str = "sqlite:///./aegis.db"

    # --- Model providers -------------------------------------------------
    # Paste your key into .env as ANTHROPIC_API_KEY=sk-ant-...
    anthropic_api_key: str = ""
    openai_api_key: str = ""

    # LiteLLM model identifier. Anthropic models are prefixed "anthropic/".
    #
    # Model ids are retired on a published schedule, so this WILL go stale.
    # If a call fails with "model ... was not found", list what your account
    # can reach and update this value:
    #   curl https://api.anthropic.com/v1/models \
    #     -H "x-api-key: $ANTHROPIC_API_KEY" -H "anthropic-version: 2023-06-01"
    #
    # Active as of December 2026: claude-haiku-4-5 (cheapest),
    # claude-sonnet-5-5, claude-opus-5, claude-opus-5-5.
    default_model: str = "anthropic/claude-haiku-4-5"

    # When true, no network calls are made: the gateway returns a deterministic
    # canned response. This lets the whole pipeline (policy checks, audit log,
    # evaluations, dashboard) run and be demoed without an API key.
    # Set MOCK_LLM=false in .env once you have added a key.
    mock_llm: bool = True

    request_timeout_seconds: float = 60.0

    # --- Governance thresholds -------------------------------------------
    # Minimum confidence before a PII finding is acted on.
    pii_min_confidence: float = 0.5
    # Injection score above which a request is blocked, per risk tier.
    injection_block_high: float = 0.45
    injection_block_limited: float = 0.65
    injection_block_minimal: float = 0.85

    # --- CORS ------------------------------------------------------------
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
