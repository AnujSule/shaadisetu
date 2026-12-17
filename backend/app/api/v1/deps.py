"""Shared FastAPI dependencies for API v1."""

from fastapi import Depends

from app.db import EventRepository, get_repository
from app.services.event_service import EventService
from app.services.optimization_service import OptimizationService


def get_event_service(repo: EventRepository = Depends(get_repository)) -> EventService:
    """Construct an EventService bound to the active repository."""
    return EventService(repo)


def get_optimization_service(
    repo: EventRepository = Depends(get_repository),
) -> OptimizationService:
    """Construct an OptimizationService bound to the active repository."""
    return OptimizationService(repo)
