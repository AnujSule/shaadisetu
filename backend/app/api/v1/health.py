"""Health endpoint for verifying service status and configuration."""

import platform

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.db import EventRepository, get_repository
from app.models.api import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    settings: Settings = Depends(get_settings),
    repo: EventRepository = Depends(get_repository),
) -> HealthResponse:
    """Verify API availability, active storage backend, and runtime Python version."""
    storage_name = "memory" if repo.__class__.__name__ == "InMemoryRepository" else settings.storage_backend
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        storage_backend=storage_name,
        python_version=platform.python_version(),
    )
