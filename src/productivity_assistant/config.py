"""Settings loaded from environment / .env."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["openai", "google_genai"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    llm_provider: Provider = "openai"
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = Field(0.0, ge=0.0, le=2.0)
    openai_api_key: SecretStr | None = None
    google_api_key: SecretStr | None = None

    database_url: str = "sqlite:///data/assistant.db"
    auto_create_tables: bool = True
    notes_dir: str = "data/notes"

    # Calendar backend: local (database) or google (Calendar REST API with an OAuth access token)
    calendar_backend: Literal["local", "google"] = "local"
    google_calendar_token: SecretStr | None = None
    google_calendar_id: str = "primary"
    google_calendar_api_url: str = "https://www.googleapis.com/calendar/v3"

    max_agent_steps: int = Field(6, ge=1, le=15)
    api_key: SecretStr | None = None
    cors_origins: str = "http://localhost:5173"

    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "mcp-productivity-assistant"

    log_level: str = "INFO"
    demo_mode: bool = False

    @field_validator(
        "openai_api_key", "google_api_key", "google_calendar_token", "api_key", "langsmith_api_key",
        mode="before",
    )  # fmt: skip
    @classmethod
    def _blank_is_none(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    def missing_credentials(self) -> list[str]:
        missing = []
        if not self.demo_mode:
            if self.llm_provider == "openai" and not self.openai_api_key:
                missing.append("OPENAI_API_KEY")
            if self.llm_provider == "google_genai" and not self.google_api_key:
                missing.append("GOOGLE_API_KEY")
        if self.calendar_backend == "google" and not self.google_calendar_token:
            missing.append("GOOGLE_CALENDAR_TOKEN")
        if self.langsmith_tracing and not self.langsmith_api_key:
            missing.append("LANGSMITH_API_KEY")
        return missing

    def server_env(self) -> dict[str, str]:
        """Environment for MCP server subprocesses (only what they need; no LLM keys)."""
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "DATABASE_URL": self.database_url,
            "NOTES_DIR": str(Path(self.notes_dir).resolve()),
            "CALENDAR_BACKEND": self.calendar_backend,
            "GOOGLE_CALENDAR_ID": self.google_calendar_id,
            "GOOGLE_CALENDAR_API_URL": self.google_calendar_api_url,
        }
        if self.google_calendar_token:
            env["GOOGLE_CALENDAR_TOKEN"] = self.google_calendar_token.get_secret_value()
        if self.database_url.startswith("sqlite:///") and not self.database_url.startswith(
            "sqlite:////"
        ):
            env["DATABASE_URL"] = "sqlite:///" + str(Path(self.database_url[10:]).resolve())
        return env


@lru_cache
def get_settings() -> Settings:
    return Settings()


def configure_environment(s: Settings) -> None:
    for k, v in {
        "OPENAI_API_KEY": s.openai_api_key,
        "GOOGLE_API_KEY": s.google_api_key,
        "LANGSMITH_API_KEY": s.langsmith_api_key,
    }.items():
        if v is not None:
            os.environ[k] = v.get_secret_value()
    if s.langsmith_tracing:
        os.environ["LANGSMITH_TRACING"] = "true"
        os.environ["LANGSMITH_PROJECT"] = s.langsmith_project
