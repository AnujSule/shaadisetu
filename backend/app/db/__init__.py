"""Database repository implementations and dependency injection helpers."""

from functools import lru_cache

from app.db.base import EventRepository
from app.db.memory import InMemoryRepository

__all__ = ["EventRepository", "InMemoryRepository", "get_repository"]


@lru_cache
def get_repository() -> EventRepository:
    """Return the configured repository singleton."""
    return InMemoryRepository()
