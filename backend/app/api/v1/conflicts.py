"""Symmetric guest conflict management endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.v1.deps import (
    get_event_service,
    require_event_planner,
    require_event_viewer,
)
from app.config import Settings, get_settings
from app.models.api import ConflictCreateRequest, ConflictListResponse
from app.models.domain import EntityId, EventRole, GuestConflict
from app.services.event_service import EventService

router = APIRouter(prefix="/events/{event_id}/conflicts", tags=["conflicts"])


@router.get("", response_model=ConflictListResponse)
def list_conflicts(
    event_id: EntityId,
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    cursor: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
    _role: Optional[EventRole] = Depends(require_event_viewer),
    service: EventService = Depends(get_event_service),
) -> ConflictListResponse:
    """List symmetric guest conflicts for an event (viewer+)."""
    page = service.list_conflicts(
        event_id,
        limit=limit or settings.default_page_limit,
        cursor=cursor,
    )
    return ConflictListResponse(items=page.items, next_cursor=page.next_cursor, limit=page.limit)


@router.post("", response_model=GuestConflict, status_code=status.HTTP_201_CREATED)
def add_conflict(
    event_id: EntityId,
    payload: ConflictCreateRequest,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> GuestConflict:
    """Register a symmetric 'must not sit together' conflict (planner+)."""
    return service.add_conflict(event_id, payload)


@router.delete("/{conflict_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conflict(
    event_id: EntityId,
    conflict_id: EntityId,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> Response:
    """Remove an existing guest conflict (planner+)."""
    service.delete_conflict(event_id, conflict_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
