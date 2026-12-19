"""Guest management API endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.v1.deps import (
    get_event_service,
    require_event_planner,
    require_event_viewer,
)
from app.config import Settings, get_settings
from app.models.api import GuestCreateRequest, GuestListResponse, GuestUpdateRequest
from app.models.domain import EntityId, EventRole, Guest, GuestFilter, RsvpStatus, Side
from app.services.event_service import EventService

router = APIRouter(prefix="/events/{event_id}/guests", tags=["guests"])


@router.get("", response_model=GuestListResponse)
def list_guests(
    event_id: EntityId,
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    cursor: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None, alias="search"),
    group_id: Optional[str] = Query(default=None),
    rsvp_status: Optional[RsvpStatus] = Query(default=None),
    side: Optional[Side] = Query(default=None),
    is_elderly: Optional[bool] = Query(default=None),
    needs_wheelchair: Optional[bool] = Query(default=None),
    meal_tag: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
    _role: Optional[EventRole] = Depends(require_event_viewer),
    service: EventService = Depends(get_event_service),
) -> GuestListResponse:
    """List, search, and filter guests with cursor pagination (viewer+)."""
    guest_filter = GuestFilter(
        search=search,
        group_id=group_id,
        rsvp_status=rsvp_status,
        side=side,
        is_elderly=is_elderly,
        needs_wheelchair=needs_wheelchair,
        meal_tag=meal_tag,
    )
    page = service.list_guests(
        event_id,
        limit=limit or settings.default_page_limit,
        cursor=cursor,
        guest_filter=guest_filter,
    )
    return GuestListResponse(items=page.items, next_cursor=page.next_cursor, limit=page.limit)


@router.post("", response_model=Guest, status_code=status.HTTP_201_CREATED)
def add_guest(
    event_id: EntityId,
    payload: GuestCreateRequest,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> Guest:
    """Add a guest to a wedding event (planner+)."""
    return service.add_guest(event_id, payload)


@router.patch("/{guest_id}", response_model=Guest)
def update_guest(
    event_id: EntityId,
    guest_id: EntityId,
    payload: GuestUpdateRequest,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> Guest:
    """Update a guest's details, RSVP status, or accessibility requirements (planner+)."""
    return service.update_guest(event_id, guest_id, payload)


@router.delete("/{guest_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_guest(
    event_id: EntityId,
    guest_id: EntityId,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> Response:
    """Remove a guest and any conflicts referencing that guest (planner+)."""
    service.delete_guest(event_id, guest_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
