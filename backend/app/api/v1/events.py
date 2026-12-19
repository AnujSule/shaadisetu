"""Event management and demo-seeding API endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, status

from app.api.v1.deps import (
    get_event_service,
    get_optional_current_user,
    require_event_admin,
    require_event_planner,
    require_event_viewer,
)
from app.config import Settings, get_settings
from app.db import EventRepository, get_repository
from app.models.api import (
    EventCreateRequest,
    EventListResponse,
    EventUpdateRequest,
    EventWorkspaceResponse,
    SeedDemoResponse,
)
from app.models.domain import EntityId, Event, EventRole, User
from app.services.demo_seed import DEFAULT_DEMO_SEED, seed_demo_wedding
from app.services.event_service import EventService

router = APIRouter(prefix="/events", tags=["events"])


@router.post("", response_model=Event, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreateRequest,
    service: EventService = Depends(get_event_service),
) -> Event:
    """Create a new wedding event (authenticated creator becomes owner)."""
    return service.create_event(payload)


@router.get("", response_model=EventListResponse)
def list_events(
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    cursor: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
    current_user: Optional[User] = Depends(get_optional_current_user),
    service: EventService = Depends(get_event_service),
) -> EventListResponse:
    """List wedding events accessible to the authenticated user."""
    page_limit = limit or settings.default_page_limit
    if settings.auth_enabled and current_user is not None:
        page = service.list_events_for_user(
            current_user.user_id, limit=page_limit, cursor=cursor
        )
        items = [ev for ev, _role in page.items]
        roles = {ev.event_id: role for ev, role in page.items}
        return EventListResponse(
            items=items,
            event_roles=roles,
            next_cursor=page.next_cursor,
            limit=page.limit,
        )
    page_all = service.list_events(limit=page_limit, cursor=cursor)
    return EventListResponse(
        items=page_all.items,
        event_roles={ev.event_id: EventRole.OWNER for ev in page_all.items},
        next_cursor=page_all.next_cursor,
        limit=page_all.limit,
    )


@router.post("/seed-demo", response_model=SeedDemoResponse)
def seed_default_demo_wedding(
    seed: int = Query(default=DEFAULT_DEMO_SEED, ge=0, le=100000),
    current_user: Optional[User] = Depends(get_optional_current_user),
    repo: EventRepository = Depends(get_repository),
) -> SeedDemoResponse:
    """Idempotently seed a 400-guest, 44-table demo wedding owned by the caller."""
    return seed_demo_wedding(repo, seed=seed, owner_user=current_user)


@router.get("/{event_id}", response_model=EventWorkspaceResponse)
def get_event_workspace(
    event_id: EntityId,
    my_role: Optional[EventRole] = Depends(require_event_viewer),
    service: EventService = Depends(get_event_service),
) -> EventWorkspaceResponse:
    """Fetch full event workspace (viewer+ role required)."""
    return service.get_workspace(event_id, my_role=my_role)


@router.patch("/{event_id}", response_model=Event)
def update_event(
    event_id: EntityId,
    payload: EventUpdateRequest,
    _role: Optional[EventRole] = Depends(require_event_admin),
    service: EventService = Depends(get_event_service),
) -> Event:
    """Update wedding event metadata or floor-plan zones (admin/owner role required)."""
    return service.update_event(event_id, payload)


@router.post("/{event_id}/seed-demo", response_model=SeedDemoResponse)
def seed_existing_event_demo(
    event_id: EntityId,
    seed: int = Query(default=DEFAULT_DEMO_SEED, ge=0, le=100000),
    _role: Optional[EventRole] = Depends(require_event_planner),
    current_user: Optional[User] = Depends(get_optional_current_user),
    repo: EventRepository = Depends(get_repository),
) -> SeedDemoResponse:
    """Idempotently populate an existing event with the 400-guest demo dataset (planner+)."""
    return seed_demo_wedding(repo, seed=seed, event_id=event_id, owner_user=current_user)
