"""Application settings loaded from environment variables / backend/.env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Recruiter.AI API"
    app_env: Literal["local", "development", "staging", "production", "test"] = "local"
    log_level: str = "INFO"
    # Comma-separated in .env: CORS_ORIGINS=http://a,http://b
    cors_origins_raw: str = Field(default="http://localhost:5173", alias="CORS_ORIGINS")

    database_url: str
    db_pool_size: int = 5
    db_max_overflow: int = 5

    supabase_url: str
    supabase_jwks_url: str
    # Server-side only key used by the backend to talk to Supabase Storage.
    # NEVER expose it to the frontend. Empty = uploads/downloads return 503.
    supabase_service_role_key: str = ""
    resumes_bucket: str = "resumes"
    signed_url_ttl_seconds: int = 300

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]

    @field_validator("database_url")
    @classmethod
    def _require_psycopg_driver(cls, value: str) -> str:
        if not value.startswith("postgresql+psycopg://"):
            raise ValueError("DATABASE_URL must start with 'postgresql+psycopg://'")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
