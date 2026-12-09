"""Application configuration with Supabase, local Postgres/SQLite, and LLM settings."""
from __future__ import annotations

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    allow_dev_auth: bool = True
    secret_key: str = "dev-secret-key-change-in-production-32bytes"

    # Supabase
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""

    # Database: Supabase Postgres URL in production, or local SQLite fallback
    database_url: str = ""

    # CORS
    cors_origins: str = (
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,"
        "https://localhost:3000,chrome-extension://*"
    )

    # Encryption (32-byte base64 key)
    master_encryption_key: str = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="

    # LLM Gateway
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:1.5b"
    llm_cloud_enabled: bool = False
    llm_monthly_budget_eur: float = 50.0

    # SMTP
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_from: str = "noreply@privacyguard.local"

    # Feature flags
    feature_social_oauth: bool = False
    feature_real_sms: bool = False
    feature_claude_cloud: bool = False

    @property
    def resolved_database_url(self) -> str:
        if self.database_url.strip():
            url = self.database_url.strip()
            if url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
            return url
        db_path = Path(__file__).resolve().parents[3] / "privacyguard_dev.db"
        return f"sqlite+aiosqlite:///{db_path.as_posix()}"

    @property
    def cors_origin_list(self) -> list[str]:
        origins = (origin.strip() for origin in self.cors_origins.split(","))
        return [origin for origin in origins if origin and origin != "*"]


settings = Settings()
