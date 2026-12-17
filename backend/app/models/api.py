"""API request and response schemas (kept separate from domain models)."""

from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.models.domain import (
    EntityId,
    Event,
    FiniteCoord,
    Guest,
    GuestConflict,
    IsoDateStr,
    NonEmptyStr,
    OptionalCleanStr,
    RsvpStatus,
    SeatAssignment,
    SeatingPlan,
    Side,
    TableShape,
    VenueTable,
    VenueZone,
)


class HealthResponse(BaseModel):
    """Health check payload for GET /api/v1/health."""

    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str
    storage_backend: str
    python_version: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# --- Event API Schemas ---


class EventCreateRequest(BaseModel):
    """Payload to create a new wedding event."""

    name: NonEmptyStr
    date: IsoDateStr
    venue_name: NonEmptyStr
    zones: list[VenueZone] = Field(default_factory=list)


class EventUpdateRequest(BaseModel):
    """Payload to partially update wedding event metadata or zones."""

    name: Optional[NonEmptyStr] = None
    date: Optional[IsoDateStr] = None
    venue_name: Optional[NonEmptyStr] = None
    status: Optional[NonEmptyStr] = None
    zones: Optional[list[VenueZone]] = None


class EventListResponse(BaseModel):
    """Cursor-paginated list of wedding events."""

    items: list[Event]
    next_cursor: Optional[str] = None
    limit: int


class EventSummaryStats(BaseModel):
    """Computed wedding overview counts derived from persisted entities."""

    total_guests: int = 0
    confirmed_guests: int = 0
    late_rsvp_guests: int = 0
    declined_guests: int = 0
    elderly_guests: int = 0
    wheelchair_guests: int = 0
    group_count: int = 0
    total_tables: int = 0
    total_capacity: int = 0
    accessible_tables: int = 0
    accessible_capacity: int = 0
    conflict_count: int = 0


class EventWorkspaceResponse(BaseModel):
    """Full event workspace payload including computed summary statistics."""

    event: Event
    tables: list[VenueTable] = Field(default_factory=list)
    guests: list[Guest] = Field(default_factory=list)
    conflicts: list[GuestConflict] = Field(default_factory=list)
    summary: EventSummaryStats
    active_plan: Optional[SeatingPlan] = None
    active_assignments: list[SeatAssignment] = Field(default_factory=list)


# --- Guest API Schemas ---


class GuestCreateRequest(BaseModel):
    """Payload to add a wedding guest."""

    name: NonEmptyStr
    side: Side = Side.MUTUAL
    group_id: NonEmptyStr
    rsvp_status: RsvpStatus = RsvpStatus.CONFIRMED
    is_elderly: bool = False
    needs_wheelchair: bool = False
    vip_tier: int = Field(default=0, ge=0, le=3)
    meal_tag: OptionalCleanStr = None
    notes: OptionalCleanStr = None


class GuestUpdateRequest(BaseModel):
    """Payload to update an existing guest's details or constraints."""

    name: Optional[NonEmptyStr] = None
    side: Optional[Side] = None
    group_id: Optional[NonEmptyStr] = None
    rsvp_status: Optional[RsvpStatus] = None
    is_elderly: Optional[bool] = None
    needs_wheelchair: Optional[bool] = None
    vip_tier: Optional[int] = Field(default=None, ge=0, le=3)
    meal_tag: OptionalCleanStr = None
    notes: OptionalCleanStr = None


class GuestListResponse(BaseModel):
    """Cursor-paginated list of guests."""

    items: list[Guest]
    next_cursor: Optional[str] = None
    limit: int


# --- Venue Table API Schemas ---


class TableUpsertItem(BaseModel):
    """Single table definition for bulk venue floor-plan configuration."""

    table_id: Optional[EntityId] = None
    label: NonEmptyStr
    capacity: int = Field(..., ge=1, le=24)
    shape: TableShape = TableShape.ROUND
    x: FiniteCoord = Field(default=0.0, ge=0.0, le=5000.0)
    y: FiniteCoord = Field(default=0.0, ge=0.0, le=5000.0)
    zone_id: OptionalCleanStr = None
    is_wheelchair_accessible: bool = False
    is_warm_comfort: bool = True
    away_from_draughts: bool = True
    vip_priority: int = Field(default=0, ge=0, le=10)


class TablesPutRequest(BaseModel):
    """Bulk create/update tables on an event's floor plan."""

    tables: list[TableUpsertItem]
    replace: bool = True


class TableUpdateRequest(BaseModel):
    """Partial update for a single venue table."""

    label: Optional[NonEmptyStr] = None
    capacity: Optional[int] = Field(default=None, ge=1, le=24)
    shape: Optional[TableShape] = None
    x: Optional[FiniteCoord] = Field(default=None, ge=0.0, le=5000.0)
    y: Optional[FiniteCoord] = Field(default=None, ge=0.0, le=5000.0)
    zone_id: OptionalCleanStr = None
    is_wheelchair_accessible: Optional[bool] = None
    is_warm_comfort: Optional[bool] = None
    away_from_draughts: Optional[bool] = None
    vip_priority: Optional[int] = Field(default=None, ge=0, le=10)


class TableListResponse(BaseModel):
    """Cursor-paginated list of venue tables."""

    items: list[VenueTable]
    next_cursor: Optional[str] = None
    limit: int


# --- Conflict API Schemas ---


class ConflictCreateRequest(BaseModel):
    """Payload to register a symmetric 'do not seat together' conflict."""

    guest_a_id: EntityId
    guest_b_id: EntityId
    reason: OptionalCleanStr = None


class ConflictListResponse(BaseModel):
    """Cursor-paginated list of guest conflicts."""

    items: list[GuestConflict]
    next_cursor: Optional[str] = None
    limit: int


# --- Demo Seeding API Schemas ---


class SeedDemoResponse(BaseModel):
    """Result of idempotent 400-guest demo wedding seeding."""

    event_id: EntityId
    created: bool
    seed: int
    tables_count: int
    guests_count: int
    conflicts_count: int
    event: Event
