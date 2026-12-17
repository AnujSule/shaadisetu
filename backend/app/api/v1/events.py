"""Event management and demo-seeding API endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, status

from app.api.v1.deps import get_event_service
from app.config import Settings, get_settings
from app.db import EventRepository, get_repository
from app.models.api import (
    EventCreateRequest,
    EventListResponse,
    EventUpdateRequest,
    EventWorkspaceResponse,
    SeedDemoResponse,
)
from app.models.domain import EntityId, Event
from app.services.demo_seed import DEFAULT_DEMO_SEED, seed_demo_wedding
from app.services.event_service import EventService

router = APIRouter(prefix="/events", tags=["events"])


@router.post("", response_model=Event, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreateRequest,
    service: EventService = Depends(get_event_service),
) -> Event:
    """Create a new wedding event."""
    return service.create_event(payload)


@router.get("", response_model=EventListResponse)
def list_events(
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    cursor: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
    service: EventService = Depends(get_event_service),
) -> EventListResponse:
    """List wedding events with cursor pagination."""
    page = service.list_events(
        limit=limit or settings.default_page_limit,
        cursor=cursor,
    )
    return EventListResponse(items=page.items, next_cursor=page.next_cursor, limit=page.limit)


@router.post("/seed-demo", response_model=SeedDemoResponse)
def seed_default_demo_wedding(
    seed: int = Query(default=DEFAULT_DEMO_SEED, ge=0, le=100000),
    repo: EventRepository = Depends(get_repository),
) -> SeedDemoResponse:
    """Idempotently seed the deterministic 400-guest, 44-table demo wedding."""
    return seed_demo_wedding(repo, seed=seed)


@router.get("/{event_id}", response_model=EventWorkspaceResponse)
def get_event_workspace(
    event_id: EntityId,
    service: EventService = Depends(get_event_service),
) -> EventWorkspaceResponse:
    """Fetch full event workspace (metadata, tables, guests, conflicts, summary)."""
    return service.get_workspace(event_id)


@router.patch("/{event_id}", response_model=Event)
def update_event(
    event_id: EntityId,
    payload: EventUpdateRequest,
    service: EventService = Depends(get_event_service),
) -> Event:
    """Update wedding event metadata or floor-plan zones."""
    return service.update_event(event_id, payload)


@router.post("/{event_id}/seed-demo", response_model=SeedDemoResponse)
def seed_existing_event_demo(
    event_id: EntityId,
    seed: int = Query(default=DEFAULT_DEMO_SEED, ge=0, le=100000),
    repo: EventRepository = Depends(get_repository),
) -> SeedDemoResponse:
    """Idempotently populate an existing event with the 400-guest demo dataset."""
    return seed_demo_wedding(repo, seed=seed, event_id=event_id)
