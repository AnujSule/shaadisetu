"""Venue table management API endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import (
    get_event_service,
    require_event_planner,
    require_event_viewer,
)
from app.config import Settings, get_settings
from app.models.api import (
    TableDeleteResponse,
    TableListResponse,
    TablesPutRequest,
    TableUpdateRequest,
)
from app.models.domain import EntityId, EventRole, VenueTable
from app.services.event_service import EventService

router = APIRouter(prefix="/events/{event_id}/tables", tags=["venue"])


@router.get("", response_model=TableListResponse)
def list_tables(
    event_id: EntityId,
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    cursor: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
    _role: Optional[EventRole] = Depends(require_event_viewer),
    service: EventService = Depends(get_event_service),
) -> TableListResponse:
    """Retrieve venue tables for an event with cursor pagination (viewer+)."""
    page = service.list_tables(
        event_id,
        limit=limit or settings.default_page_limit,
        cursor=cursor,
    )
    return TableListResponse(items=page.items, next_cursor=page.next_cursor, limit=page.limit)


@router.put("", response_model=list[VenueTable])
def put_tables(
    event_id: EntityId,
    payload: TablesPutRequest,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> list[VenueTable]:
    """Bulk create or update venue floor-plan tables (planner+)."""
    return service.put_tables(event_id, payload)


@router.patch("/{table_id}", response_model=VenueTable)
def update_table(
    event_id: EntityId,
    table_id: EntityId,
    payload: TableUpdateRequest,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> VenueTable:
    """Partially update an individual venue table (planner+)."""
    return service.update_table(event_id, table_id, payload)


@router.delete("/{table_id}", response_model=TableDeleteResponse)
def delete_table(
    event_id: EntityId,
    table_id: EntityId,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: EventService = Depends(get_event_service),
) -> TableDeleteResponse:
    """Remove a table from the floor plan (planner+; 409 while guests are seated)."""
    return service.delete_table(event_id, table_id)
