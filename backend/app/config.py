"""Application configuration loaded from environment variables / .env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore",
                                      populate_by_name=True)

    llm_provider: str = "gemini"
    gemini_api_key: str | None = Field(None, validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"))
    gemini_model: str = "gemini-3.5-flash-lite"
    # "auto" detects whether the model accepts tools + response schema in one call; "true"/"false" force it.
    gemini_structured_with_tools: str = "auto"
    gemini_thinking_budget: int | None = None
    llm_temperature: float = 0.1
    llm_request_timeout_seconds: float = 60
    llm_max_api_retries: int = 2

    agent_max_iterations: int = Field(8, ge=1, le=20)
    agent_max_tool_calls: int = Field(12, ge=1, le=50)
    agent_tool_timeout_seconds: float = Field(15, gt=0)
    agent_max_format_retries: int = Field(2, ge=0, le=5)
    agent_history_turns: int = Field(6, ge=0, le=20)

    currency: str = "INR"
    database_path: str = "data/expense_detective.db"
    log_dir: str = "logs"
    log_level: str = "INFO"
    log_max_mb: int = Field(5, ge=1, le=500)
    log_backup_count: int = Field(5, ge=0, le=50)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def llm_model(self) -> str:
        return self.gemini_model

    @property
    def llm_configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def llm_key_env(self) -> str:
        return "GEMINI_API_KEY"

    @property
    def db_file(self) -> Path:
        p = Path(self.database_path)
        return p if p.is_absolute() else BACKEND_DIR / p

    @property
    def log_path(self) -> Path:
        p = Path(self.log_dir)
        return p if p.is_absolute() else BACKEND_DIR / p

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
