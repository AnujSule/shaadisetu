"""Venue floor-plan layout endpoints backing the interactive seating canvas."""

from typing import Optional

from fastapi import APIRouter, Body, Depends, Query, Response, status

from app.api.v1.deps import get_event_service
from app.config import Settings, get_settings
from app.models.api import (
    LayoutSnapshotCreateRequest,
    LayoutSnapshotListResponse,
    LayoutValidationResponse,
    VenueLayoutPutRequest,
    VenueLayoutResponse,
    VenueLayoutValidateRequest,
)
from app.models.domain import EntityId, VenueLayoutSnapshot
from app.services.event_service import EventService

router = APIRouter(prefix="/events/{event_id}/layout", tags=["layout"])


@router.get("", response_model=VenueLayoutResponse)
def get_venue_layout(
    event_id: EntityId,
    service: EventService = Depends(get_event_service),
) -> VenueLayoutResponse:
    """Return venue dimensions, zones, fixtures, table geometry and placement issues."""
    return service.get_layout(event_id)


@router.put("", response_model=VenueLayoutResponse)
def put_venue_layout(
    event_id: EntityId,
    payload: VenueLayoutPutRequest = Body(default_factory=VenueLayoutPutRequest),
    service: EventService = Depends(get_event_service),
) -> VenueLayoutResponse:
    """Atomically save canvas dimensions, zones, fixtures and table geometry."""
    return service.put_layout(event_id, payload)


@router.post("/validate", response_model=LayoutValidationResponse)
def validate_venue_layout(
    event_id: EntityId,
    payload: VenueLayoutValidateRequest = Body(
        default_factory=VenueLayoutValidateRequest
    ),
    service: EventService = Depends(get_event_service),
) -> LayoutValidationResponse:
    """Check a prospective floor plan for out-of-bounds and overlapping placement."""
    return service.validate_layout_request(event_id, payload)


@router.get("/snapshots", response_model=LayoutSnapshotListResponse)
def list_layout_snapshots(
    event_id: EntityId,
    limit: Optional[int] = Query(default=None, ge=1, le=200),
    cursor: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
    service: EventService = Depends(get_event_service),
) -> LayoutSnapshotListResponse:
    """List saved venue layouts, newest first."""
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
    service: EventService = Depends(get_event_service),
) -> VenueLayoutSnapshot:
    """Save the current floor plan under a restorable name."""
    return service.save_layout_snapshot(event_id, payload)


@router.post("/snapshots/{snapshot_id}/restore", response_model=VenueLayoutResponse)
def restore_layout_snapshot(
    event_id: EntityId,
    snapshot_id: EntityId,
    service: EventService = Depends(get_event_service),
) -> VenueLayoutResponse:
    """Restore a previously saved venue layout."""
    return service.restore_layout_snapshot(event_id, snapshot_id)


@router.delete("/snapshots/{snapshot_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_layout_snapshot(
    event_id: EntityId,
    snapshot_id: EntityId,
    service: EventService = Depends(get_event_service),
) -> Response:
    """Delete a saved venue layout."""
    service.delete_layout_snapshot(event_id, snapshot_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
