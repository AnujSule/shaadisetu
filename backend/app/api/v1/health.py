"""Health endpoint for verifying service status, database readiness, and configuration."""

import platform

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.db import EventRepository, get_repository
from app.models.api import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    settings: Settings = Depends(get_settings),
    repo: EventRepository = Depends(get_repository),
) -> HealthResponse | JSONResponse:
    """Verify API availability, active storage backend, DB readiness, and auth mode."""
    storage_name = (
        "memory"
        if repo.__class__.__name__ == "InMemoryRepository"
        else settings.storage_backend
    )
    db_ready = repo.ping()
    payload = HealthResponse(
        status="ok" if db_ready else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        storage_backend=storage_name,
        database_ready=db_ready,
        alembic_revision=repo.alembic_revision(),
        auth_enabled=settings.auth_enabled,
        python_version=platform.python_version(),
    )
    if not db_ready:
        return JSONResponse(status_code=503, content=payload.model_dump(mode="json"))
    return payload
