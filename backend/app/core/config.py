"""Application configuration loaded from environment variables / .env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "InsightIQ"
    environment: str = Field(default="development", description="development | test | production")
    debug: bool = False
    api_prefix: str = "/api/v1"

    # Database: PostgreSQL in docker/production, SQLite fallback for local dev & tests.
    database_url: str = f"sqlite:///{(PROJECT_DIR / 'storage' / 'insightiq.db').as_posix()}"

    # Security
    secret_key: str = "CHANGE-ME-dev-only-secret-key-please-override-0123456789"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    password_reset_minutes: int = 30
    # In development the reset token is returned by the API because no mail server is configured.
    expose_reset_token: bool = True

    # Outgoing email (password reset). Leave SMTP_HOST empty to disable sending.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "InsightIQ <no-reply@localhost>"
    smtp_security: str = "starttls"  # starttls | ssl | none
    # Public URL of the frontend, used to build links in emails.
    frontend_url: str = "http://localhost:5173"

    # Background-job recovery (see app/services/job_recovery.py)
    job_sweeper_enabled: bool = True
    job_sweep_seconds: int = 60
    job_stale_minutes: int = 10  # a running import older than this is treated as interrupted
    job_queue_grace_seconds: int = 30

    # Redis (optional). When set, rate limits and the KPI cache are shared by all workers.
    redis_url: str = ""

    cors_origins: list[str] =["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080"]

    # Single-container hosting (e.g. Hugging Face Spaces): serve the built frontend from this directory.
    static_dir: str = ""
    # Space-separated origins allowed to embed the app in a frame (empty = no framing allowed).
    frame_ancestors: str = ""
    # SameSite for the refresh cookie: strict (default) | lax | none (needed when the app is embedded cross-site).
    refresh_cookie_samesite: str = "strict"

    # Storage / uploads
    storage_dir: Path = PROJECT_DIR / "storage"
    max_upload_mb: int = 50
    allowed_extensions: tuple[str, ...] = (".csv", ".xlsx", ".xls")

    # AI
    ai_provider: str = "ollama"  # ollama | none
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"
    ai_timeout_seconds: float = 60.0
    ollama_num_ctx: int = 8192  # lower (e.g. 4096) on machines with little RAM
    ollama_keep_alive: str = "5m"  # how long Ollama keeps the model loaded after a request
    # llm_first: the LLM answers everything it can (deterministic engine as fallback).
    # engine_first: questions the deterministic engine understands are answered instantly by it; the LLM only
    # handles the rest – recommended for small/slow local models.
    ai_routing: str = "llm_first"

    # Query sandbox
    query_timeout_seconds: float = 10.0
    query_row_limit: int = 1000

    # Rate limiting (requests per window per client)
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 20
    rate_limit_default_per_minute: int = 300
    rate_limit_ai_per_minute: int = 30

    # Development demo account (created by scripts/seed_demo.py only)
    demo_email: str = "demo@insightiq.dev"
    demo_password: str = "DemoPass123!"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.environment == "production" and s.secret_key.startswith("CHANGE-ME"):
        raise RuntimeError("SECRET_KEY must be set in production")
    if s.environment == "production":
        s.expose_reset_token = False
    s.storage_dir.mkdir(parents=True, exist_ok=True)
    return s
