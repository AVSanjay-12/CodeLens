from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "CodeLens API"
    app_version: str = "0.1.0"
    environment: str = "development"

    api_prefix: str = "/api"

    database_url: str
    redis_url: str = "redis://localhost:6379/0"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5-coder:7b"

    repository_storage_path: Path = PROJECT_ROOT / ".data" / "repositories"
    git_clone_timeout_seconds: int = Field(default=120, gt=0)
    indexing_worker_poll_seconds: float = Field(default=2, gt=0)

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached application settings instance."""
    return Settings()
