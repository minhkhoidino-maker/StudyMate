"""App settings, read once from environment variables / the .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_ENV: str = "dev"  # dev | test | prod
    APP_TIMEZONE: str = "Asia/Ho_Chi_Minh"
    DATABASE_URL: str = "sqlite:///data/studymate.db"
    UPLOAD_DIR: Path = Path("data/uploads")
    FRONTEND_ORIGIN: str = "http://localhost:5173"
    SECRET_KEY: str = "change-me-in-.env"

    # Auth (ACC-02, ACC-04)
    SESSION_IDLE_HOURS: int = 2
    REMEMBER_ME_DAYS: int = 7
    MAX_FAILED_LOGINS: int = 5
    LOCKOUT_MINUTES: int = 5
    GUEST_ENABLED: bool = True  # ACC-11: one-click guest accounts (turn off for a public deploy)
    GUEST_PER_HOUR: int = 10  # R7: new guest accounts per IP address per hour (0 = no limit)
    CHAT_PER_MINUTE: int = 20  # R7: chat requests per user per minute, protects the AI quota

    # Library (LIB-01, LIB-09)
    MAX_FILE_MB: int = 20
    USER_QUOTA_MB: int = 200
    CHUNK_CHARS: int = 800
    CHUNK_OVERLAP: int = 100

    # AI (docs/ai-integration.md). LLM_PROVIDER: stub | gemini
    LLM_PROVIDER: str = "stub"
    GEMINI_API_KEY: str = ""
    GEMINI_CHAT_MODEL: str = "gemini-2.5-flash"
    GEMINI_EMBED_MODEL: str = "gemini-embedding-001"
    LLM_TIMEOUT_S: float = 20.0
    LLM_MAX_RETRIES: int = 1
    RETRIEVAL_TOP_K: int = 6
    RETRIEVAL_MIN_SCORE: float = 0.25


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings object."""
    return Settings()
