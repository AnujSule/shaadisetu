"""Immutable audit-history API endpoint for tracking changes per wedding event."""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_event_service, require_event_viewer
from app.config import Settings, get_settings
from app.models.api import AuditLogListResponse
from app.models.domain import EntityId, EventRole
from app.services.event_service import EventService

router = APIRouter(prefix="/events/{event_id}/audit-logs", tags=["audit"])


@router.get("", response_model=AuditLogListResponse)
def list_event_audit_logs(
    event_id: EntityId,
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    cursor: Optional[str] = Query(default=None),
    entity_type: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
    _role: Optional[EventRole] = Depends(require_event_viewer),
    service: EventService = Depends(get_event_service),
) -> AuditLogListResponse:
    """List audit history entries for an event, newest first (viewer+)."""
    page = service.list_audit_logs(
        event_id,
        limit=limit or settings.default_page_limit,
        cursor=cursor,
        entity_type=entity_type,
        action=action,
    )
    return AuditLogListResponse(
        items=page.items, next_cursor=page.next_cursor, limit=page.limit
    )
