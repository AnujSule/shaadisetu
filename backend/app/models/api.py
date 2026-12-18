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
    PlanStatus,
    PlanTrigger,
    RsvpStatus,
    SeatAssignment,
    SeatingPlan,
    SeatingPlanSummary,
    OptimizerWeights,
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
    pending_guests: int = 0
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


# --- Seating Optimization API Schemas ---


class PreviousAssignmentInput(BaseModel):
    """Soft previous guest-to-table assignment used to minimize re-optimization churn."""

    guest_id: EntityId
    table_id: EntityId
    is_locked: bool = False


class LockedAssignmentInput(BaseModel):
    """Hard pinned guest-to-table assignment enforced by the solver."""

    guest_id: EntityId
    table_id: EntityId
    is_locked: bool = True


AssignmentLockInput = LockedAssignmentInput


class OptimizePlanRequest(BaseModel):
    """Configuration payload for generating a seating plan."""

    time_limit_sec: float = Field(default=10.0, gt=0.0, le=120.0)
    random_seed: Optional[int] = Field(default=42, ge=0, le=2_147_483_647)
    num_search_workers: int = Field(default=4, ge=1, le=16)
    trigger: PlanTrigger = PlanTrigger.INITIAL
    weights: OptimizerWeights = Field(default_factory=OptimizerWeights)
    previous_plan_id: Optional[EntityId] = None
    previous_assignments: list[PreviousAssignmentInput] = Field(default_factory=list)
    locked_assignments: list[LockedAssignmentInput] = Field(default_factory=list)
    persist: bool = True
    activate: bool = True


class OptimizePlanResponse(BaseModel):
    """Structured result of running the seating optimizer for an event."""

    status: PlanStatus
    persisted: bool
    plan: Optional[SeatingPlan] = None
    assignments: list[SeatAssignment] = Field(default_factory=list)
    summary: SeatingPlanSummary
    diagnostics: list[dict[str, object]] = Field(default_factory=list)


class PlanDetailResponse(BaseModel):
    """Persisted seating plan with its individual SeatAssignment records."""

    plan: SeatingPlan
    assignments: list[SeatAssignment]
    summary: Optional[SeatingPlanSummary] = None


class PlanListResponse(BaseModel):
    """Cursor-paginated list of persisted seating plans."""

    items: list[SeatingPlan]
    next_cursor: Optional[str] = None
    limit: int


class ActivatePlanResponse(BaseModel):
    """Result of explicitly activating a validated seating plan."""

    event: Event
    plan: SeatingPlan


class MoveGuestRequest(BaseModel):
    """Request to manually reassign a confirmed guest to another table."""

    guest_id: EntityId
    target_table_id: EntityId
    lock_after_move: Optional[bool] = None


class LockAssignmentRequest(BaseModel):
    """Request to persist or clear a seat lock on a guest assignment."""

    is_locked: bool


class GuestAssignmentDiffItem(BaseModel):
    """Per-guest diff entry comparing a candidate plan against a baseline plan."""

    guest_id: EntityId
    name: str
    group_id: str
    rsvp_status: RsvpStatus
    baseline_table_id: Optional[EntityId] = None
    baseline_table_label: Optional[str] = None
    candidate_table_id: Optional[EntityId] = None
    candidate_table_label: Optional[str] = None


class TableOccupancyDelta(BaseModel):
    """Per-table seat count change between baseline and candidate plans."""

    table_id: EntityId
    label: str
    capacity: int
    baseline_count: int
    candidate_count: int
    delta: int


class PlanComparisonResponse(BaseModel):
    """Server-side diff comparing a candidate plan against a baseline plan."""

    baseline_plan_id: Optional[EntityId] = None
    candidate_plan_id: EntityId
    changed_count: int
    unchanged_count: int
    newly_assigned_count: int
    removed_or_unconfirmed_count: int
    unassigned_confirmed_count: int
    baseline_group_cohesion_pct: Optional[float] = None
    candidate_group_cohesion_pct: float
    group_cohesion_delta_pct: Optional[float] = None
    changed_guests: list[GuestAssignmentDiffItem] = Field(default_factory=list)
    newly_assigned_guests: list[GuestAssignmentDiffItem] = Field(default_factory=list)
    removed_or_unconfirmed_guests: list[GuestAssignmentDiffItem] = Field(default_factory=list)
    unassigned_confirmed_guests: list[GuestAssignmentDiffItem] = Field(default_factory=list)
    table_occupancy_deltas: list[TableOccupancyDelta] = Field(default_factory=list)
