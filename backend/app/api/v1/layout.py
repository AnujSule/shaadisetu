"""Venue floor-plan layout endpoints backing the interactive seating canvas."""

from typing import Optional

from fastapi import APIRouter, Body, Depends, Query, Response, status

from app.api.v1.deps import (
    get_event_service,
    require_event_planner,
    require_event_viewer,
)
from app.config import Settings, get_settings
from app.models.api import (
    LayoutSnapshotCreateRequest,
    LayoutSnapshotListResponse,
    LayoutValidationResponse,
    VenueLayoutPutRequest,
    VenueLayoutResponse,
    VenueLayoutValidateRequest,
)
from app.models.domain import EntityId, EventRole, VenueLayoutSnapshot
from app.services.event_service import EventService

router = APIRouter(prefix="/events/{event_id}/layout", tags=["layout"])


@router.get("", response_model=VenueLayoutResponse)
def get_venue_layout(
    event_id: EntityId,
    _role: Optional[EventRole] = Depends(require_event_viewer),
    service: EventService = Depends(get_event_service),
) -> VenueLayoutResponse:
    """Return venue dimensions, zones, fixtures, table geometry and placement issues (viewer+)."""
    return service.get_layout(event_id)


@router.put("", response_model=VenueLayoutResponse)
def put_venue_layout(
    event_id: EntityId,
    payload: VenueLayoutPutRequest = Body(default_factory=VenueLayoutPutRequest),
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> VenueLayoutResponse:
    """Atomically save canvas dimensions, zones, fixtures and table geometry (planner+)."""
    return service.put_layout(event_id, payload)


@router.post("/validate", response_model=LayoutValidationResponse)
def validate_venue_layout(
    event_id: EntityId,
    payload: VenueLayoutValidateRequest = Body(
        default_factory=VenueLayoutValidateRequest
    ),
    _role: Optional[EventRole] = Depends(require_event_viewer),
    service: EventService = Depends(get_event_service),
) -> LayoutValidationResponse:
    """Check a prospective floor plan for out-of-bounds and overlapping placement (viewer+)."""
    return service.validate_layout_request(event_id, payload)


@router.get("/snapshots", response_model=LayoutSnapshotListResponse)
def list_layout_snapshots(
    event_id: EntityId,
    limit: Optional[int] = Query(default=None, ge=1, le=200),
    cursor: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
    _role: Optional[EventRole] = Depends(require_event_viewer),
    service: EventService = Depends(get_event_service),
) -> LayoutSnapshotListResponse:
    """List saved venue layouts, newest first (viewer+)."""
    page = service.list_layout_snapshots(
        event_id, limit=limit or settings.default_page_limit, cursor=cursor
    )
    return LayoutSnapshotListResponse(
        items=page.items, next_cursor=page.next_cursor, limit=page.limit
    )


@router.post(
    "/snapshots",
    response_model=VenueLayoutSnapshot,
    status_code=status.HTTP_201_CREATED,
)
def create_layout_snapshot(
    event_id: EntityId,
    payload: LayoutSnapshotCreateRequest,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> VenueLayoutSnapshot:
    """Save the current floor plan under a restorable name (planner+)."""
    return service.save_layout_snapshot(event_id, payload)


@router.post("/snapshots/{snapshot_id}/restore", response_model=VenueLayoutResponse)
def restore_layout_snapshot(
    event_id: EntityId,
    snapshot_id: EntityId,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> VenueLayoutResponse:
    """Restore a previously saved venue layout (planner+)."""
    return service.restore_layout_snapshot(event_id, snapshot_id)


@router.delete("/snapshots/{snapshot_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_layout_snapshot(
    event_id: EntityId,
    snapshot_id: EntityId,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> Response:
    """Delete a saved venue layout (planner+)."""
    service.delete_layout_snapshot(event_id, snapshot_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
