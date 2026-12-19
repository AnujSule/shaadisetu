"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOCAL_DATA_DIR = REPO_ROOT / ".local-data"
DEFAULT_SQLITE_PATH = DEFAULT_LOCAL_DATA_DIR / "shaadisetu.db"
DEFAULT_BACKUP_DIR = DEFAULT_LOCAL_DATA_DIR / "backups"


class Settings(BaseSettings):
    """Runtime settings for ShaadiSetu API."""

    model_config = SettingsConfigDict(
        env_prefix="SHAADISETU_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ShaadiSetu API"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    environment: Literal["local", "dev", "prod"] = "local"
    storage_backend: Literal["memory", "sqlite", "postgres"] = "sqlite"
    database_url: Optional[str] = None
    sqlite_busy_timeout_ms: int = Field(default=5000, ge=100, le=60000)
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    auto_migrate: bool = True
    backup_dir: Optional[str] = None
    auth_enabled: bool = True
    session_ttl_hours: int = Field(default=168, ge=1, le=24 * 90)
    invite_ttl_hours: int = Field(default=72, ge=1, le=24 * 30)
    session_cookie_name: str = "shaadisetu_session"
    session_cookie_secure: bool = False
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )
    default_page_limit: int = Field(default=100, ge=1, le=500)

    @model_validator(mode="after")
    def validate_storage_and_security_settings(self) -> "Settings":
        if self.storage_backend == "postgres" and not self.database_url:
            raise ValueError(
                "SHAADISETU_DATABASE_URL is required when storage_backend='postgres'"
            )
        if self.environment == "prod" and not self.auth_enabled:
            raise ValueError(
                "SHAADISETU_AUTH_ENABLED cannot be false when environment='prod'"
            )
        return self

    def resolved_database_url(self) -> Optional[str]:
        """Return the concrete SQLAlchemy URL for the configured storage backend."""
        if self.storage_backend == "memory":
            return None
        if self.database_url:
            return self.database_url
        DEFAULT_LOCAL_DATA_DIR.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{DEFAULT_SQLITE_PATH}"

    def resolved_backup_dir(self) -> Path:
        """Return the directory used for local database backups."""
        if self.backup_dir:
            return Path(self.backup_dir)
        return DEFAULT_BACKUP_DIR


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
