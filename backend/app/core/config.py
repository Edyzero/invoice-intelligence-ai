"""Environment-based application configuration via Pydantic Settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.access import Account

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    invoice_users: dict[str,Account] | None = None
    app_name: str = "Invoice Intelligence AI"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"

    # Storage & Database
    database_url: str = f"sqlite:///{(REPO_ROOT / 'storage' / 'invoice_intelligence.db').as_posix()}"
    checkpoint_db_path: str = str(REPO_ROOT / "storage" / "langgraph_checkpoints.db")
    storage_dir: str = str(REPO_ROOT / "storage")

    # Ingestion & Validation Limits
    max_file_size_mb: int = Field(default=15, ge=1, le=50)
    max_pages: int = Field(default=10, ge=1, le=50)
    rate_limit_per_minute: int = Field(default=120, ge=10, le=5000)
    price_tolerance_pct: float = Field(default=2.0, ge=0.0, le=50.0)
    quantity_tolerance_pct: float = Field(default=0.0, ge=0.0, le=50.0)
    money_tolerance_abs: float = Field(default=0.02, ge=0.0, le=10.0)

    # OCR
    tesseract_cmd: str = ""

    # Provider settings
    default_provider: str = "deterministic"

    # Ollama (local text-only LLM)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:latest"
    ollama_timeout_seconds: float = Field(default=60.0, ge=5.0, le=300.0)

    # Gemini (multimodal cloud — explicit opt-in only)
    enable_cloud_providers: bool = False
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_timeout_seconds: float = Field(default=45.0, ge=5.0, le=180.0)

    # Fixture provider (automated testing only)
    enable_fixture_provider: bool = False

    # Workflow bounds
    workflow_max_retries: int = Field(default=2, ge=0, le=5)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.storage_dir)
        if not p.is_absolute():
            p = (REPO_ROOT / p).resolve()
        return p

    @property
    def checkpoint_path(self) -> Path:
        p = Path(self.checkpoint_db_path)
        if not p.is_absolute():
            p = (REPO_ROOT / p).resolve()
        return p

    @property
    def repo_root(self) -> Path:
        return REPO_ROOT


@lru_cache
def get_settings() -> Settings:
    return Settings()
