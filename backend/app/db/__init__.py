"""Database repository implementations and thread-safe dependency injection helpers."""

import threading
from typing import Optional

from app.config import get_settings
from app.db.base import EventRepository
from app.db.memory import InMemoryRepository
from app.db.sqlalchemy_repo import SQLAlchemyRepository

__all__ = [
    "EventRepository",
    "InMemoryRepository",
    "SQLAlchemyRepository",
    "close_repository",
    "get_repository",
]

_REPO_LOCK = threading.Lock()
_REPO_INSTANCE: Optional[EventRepository] = None


def get_repository() -> EventRepository:
    """Return the configured repository singleton (thread-safe initialization)."""
    global _REPO_INSTANCE
    if _REPO_INSTANCE is not None:
        return _REPO_INSTANCE
    with _REPO_LOCK:
        if _REPO_INSTANCE is not None:
            return _REPO_INSTANCE
        settings = get_settings()
        if settings.storage_backend == "memory":
            _REPO_INSTANCE = InMemoryRepository()
        else:
            database_url = settings.resolved_database_url()
            assert database_url is not None
            _REPO_INSTANCE = SQLAlchemyRepository.from_url(
                database_url,
                auto_migrate=settings.auto_migrate,
                sqlite_busy_timeout_ms=settings.sqlite_busy_timeout_ms,
                pool_size=settings.db_pool_size,
                max_overflow=settings.db_max_overflow,
            )
        return _REPO_INSTANCE


def close_repository() -> None:
    """Dispose the active repository connection pool (if initialized) and clear cache."""
    global _REPO_INSTANCE
    with _REPO_LOCK:
        repo = _REPO_INSTANCE
        _REPO_INSTANCE = None
    if repo is not None:
        repo.dispose()


# Preserve compatibility with existing tests that call get_repository.cache_clear().
get_repository.cache_clear = close_repository  # type: ignore[attr-defined]
