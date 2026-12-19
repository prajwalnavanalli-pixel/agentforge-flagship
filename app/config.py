from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AGENTFORGE_",
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "development"
    llm_provider: str = "local"  # local | openai | ollama
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"

    max_steps: int = 8
    sql_row_limit: int = 50
    sql_timeout_seconds: float = 2.0
    require_hitl_for_risk: bool = True

    db_path: str = "data/agentforge.db"
    analytics_db_path: str = "data/enterprise_analytics.db"
    kb_dir: str = "knowledge_base"

    @property
    def resolved_db_path(self) -> Path:
        p = Path(self.db_path)
        return p if p.is_absolute() else ROOT_DIR / p

    @property
    def resolved_analytics_db_path(self) -> Path:
        p = Path(self.analytics_db_path)
        return p if p.is_absolute() else ROOT_DIR / p

    @property
    def resolved_kb_dir(self) -> Path:
        p = Path(self.kb_dir)
        return p if p.is_absolute() else ROOT_DIR / p


def get_settings() -> Settings:
    return Settings()
