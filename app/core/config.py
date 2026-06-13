"""Application configuration loaded from environment variables."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings read from environment variables (see .env.example)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Project
    PROJECT_NAME: str = "Users API"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "dev"

    # Database. For a quick local run use sqlite+aiosqlite:///./users.db
    DATABASE_URL: str = "postgresql+asyncpg://users:users@db:5432/users_db"

    # JWT
    JWT_SECRET_KEY: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Verification
    VERIFICATION_CODE_TTL_MINUTES: int = 30
    UNVERIFIED_RETENTION_DAYS: int = 2

    # SMTP. If SMTP_HOST is set, codes are emailed; otherwise printed to console.
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str | None = None
    SMTP_USE_TLS: bool = True

    # Celery
    CELERY_BROKER_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/1"
    CLEANUP_INTERVAL_SECONDS: int = 3600

    # Optional admin created on startup
    FIRST_ADMIN_EMAIL: str | None = None
    FIRST_ADMIN_PASSWORD: str | None = None


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance."""
    return Settings()


settings = get_settings()
