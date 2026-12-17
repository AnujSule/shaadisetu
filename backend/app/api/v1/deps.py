"""Shared FastAPI dependencies for API v1."""

from fastapi import Depends

from app.db import EventRepository, get_repository
from app.services.event_service import EventService


def get_event_service(repo: EventRepository = Depends(get_repository)) -> EventService:
    """Construct an EventService bound to the active repository."""
    return EventService(repo)
