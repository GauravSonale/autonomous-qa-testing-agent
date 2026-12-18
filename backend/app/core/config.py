"""Application settings and configuration management."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Autonomous QA Testing Agent"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: List[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # Security & JWT
    SECRET_KEY: str = "dev-only-change-this-secret-key-at-least-32-chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 120

    # SSRF & Automation Safety
    ALLOW_LOCALHOST_TESTING: bool = False
    MAX_SCAN_PAGES: int = 10
    BROWSER_TIMEOUT_MS: int = 20000
    ARTIFACTS_DIR: str = "./artifacts"

    # Database & Cache
    DATABASE_URL: str = "sqlite:///./autonomous_qa.db"
    REDIS_URL: str = "redis://localhost:6379/0"

    # AI Configuration
    AI_MODE: str = "auto"  # auto | openai | safe_dev
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    @property
    def artifacts_path(self) -> Path:
        path = Path(self.ARTIFACTS_DIR).resolve()
        path.mkdir(parents=True, exist_ok=True)
        (path / "screenshots").mkdir(parents=True, exist_ok=True)
        (path / "reports").mkdir(parents=True, exist_ok=True)
        return path

    @property
    def effective_ai_mode(self) -> str:
        """Return whether live OpenAI or deterministic safe_dev mode is active."""
        mode = (self.AI_MODE or "auto").lower().strip()
        has_key = bool(self.OPENAI_API_KEY and self.OPENAI_API_KEY.strip())
        if mode == "safe_dev":
            return "safe_dev"
        if mode == "openai":
            return "openai" if has_key else "safe_dev"
        return "openai" if has_key else "safe_dev"


@lru_cache
def get_settings() -> Settings:
    return Settings()
