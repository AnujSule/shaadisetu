"""API request and response schemas (kept separate from domain models)."""

from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.models.domain import (
    MAX_CANVAS_COORD,
    MIN_VENUE_DIMENSION,
    AuditLogEntry,
    EntityId,
    Event,
    EventInvitation,
    EventMember,
    EventRole,
    FiniteCoord,
    Guest,
    GuestConflict,
    IsoDateStr,
    NonEmptyStr,
    OptionalCleanStr,
    OptionalFiniteCoord,
    PlanStatus,
    PlanTrigger,
    RsvpStatus,
    SeatAssignment,
    SeatingPlan,
    SeatingPlanSummary,
    OptimizerWeights,
    Side,
    TablePurpose,
    TableShape,
    User,
    VenueFixture,
    VenueLayoutSnapshot,
    VenueTable,
    VenueZone,
)


class HealthResponse(BaseModel):
    """Health check payload for GET /api/v1/health."""

    status: Literal["ok", "degraded"] = "ok"
    service: str
    version: str
    environment: str
    storage_backend: str
    database_ready: bool = True
    alembic_revision: Optional[str] = None
    auth_enabled: bool = True
    python_version: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# --- Event API Schemas ---


class EventCreateRequest(BaseModel):
    """Payload to create a new wedding event."""

    name: NonEmptyStr
    date: IsoDateStr
    venue_name: NonEmptyStr
    zones: list[VenueZone] = Field(default_factory=list)
    fixtures: list[VenueFixture] = Field(default_factory=list)
    venue_width: FiniteCoord = Field(
        default=1200.0, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD
    )
    venue_height: FiniteCoord = Field(
        default=820.0, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD
    )
    grid_size: FiniteCoord = Field(default=10.0, ge=1.0, le=200.0)


class EventUpdateRequest(BaseModel):
    """Payload to partially update wedding event metadata, zones, or canvas geometry."""

    name: Optional[NonEmptyStr] = None
    date: Optional[IsoDateStr] = None
    venue_name: Optional[NonEmptyStr] = None
    status: Optional[NonEmptyStr] = None
    zones: Optional[list[VenueZone]] = None
    fixtures: Optional[list[VenueFixture]] = None
    venue_width: Optional[FiniteCoord] = Field(
        default=None, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD
    )
    venue_height: Optional[FiniteCoord] = Field(
        default=None, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD
    )
    grid_size: Optional[FiniteCoord] = Field(default=None, ge=1.0, le=200.0)
    expected_version: Optional[int] = Field(default=None, ge=1)


class EventListResponse(BaseModel):
    """Cursor-paginated list of wedding events accessible to the current user."""

    items: list[Event]
    event_roles: dict[str, EventRole] = Field(default_factory=dict)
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
    my_role: Optional[EventRole] = None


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
    x: FiniteCoord = Field(default=0.0, ge=0.0, le=MAX_CANVAS_COORD)
    y: FiniteCoord = Field(default=0.0, ge=0.0, le=MAX_CANVAS_COORD)
    width: OptionalFiniteCoord = Field(default=None, gt=0.0, le=2000.0)
    height: OptionalFiniteCoord = Field(default=None, gt=0.0, le=2000.0)
    rotation_deg: FiniteCoord = Field(default=0.0, ge=0.0, lt=360.0)
    purpose: TablePurpose = TablePurpose.STANDARD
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
    x: Optional[FiniteCoord] = Field(default=None, ge=0.0, le=MAX_CANVAS_COORD)
    y: Optional[FiniteCoord] = Field(default=None, ge=0.0, le=MAX_CANVAS_COORD)
    width: OptionalFiniteCoord = Field(default=None, gt=0.0, le=2000.0)
    height: OptionalFiniteCoord = Field(default=None, gt=0.0, le=2000.0)
    rotation_deg: Optional[FiniteCoord] = Field(default=None, ge=0.0, lt=360.0)
    purpose: Optional[TablePurpose] = None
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


class TableDeleteResponse(BaseModel):
    """Result of removing a table from the venue floor plan."""

    table_id: EntityId
    deleted: bool
    remaining_tables: int


# --- Venue Layout (Phase 4 interactive canvas) API Schemas ---


class LayoutIssue(BaseModel):
    """Single geometric placement problem detected on the venue floor plan."""

    code: NonEmptyStr
    severity: Literal["error", "warning"] = "error"
    message: NonEmptyStr
    table_ids: list[str] = Field(default_factory=list)
    fixture_ids: list[str] = Field(default_factory=list)
    zone_ids: list[str] = Field(default_factory=list)


class VenueLayoutResponse(BaseModel):
    """Complete top-down floor plan: canvas size, zones, fixtures and table geometry."""

    event_id: EntityId
    venue_name: str
    venue_width: float
    venue_height: float
    grid_size: float
    zones: list[VenueZone] = Field(default_factory=list)
    fixtures: list[VenueFixture] = Field(default_factory=list)
    tables: list[VenueTable] = Field(default_factory=list)
    issues: list[LayoutIssue] = Field(default_factory=list)
    event_version: int = 1


class LayoutTableGeometryInput(BaseModel):
    """Geometry-only update for one existing table during a layout save."""

    table_id: EntityId
    x: FiniteCoord = Field(..., ge=0.0, le=MAX_CANVAS_COORD)
    y: FiniteCoord = Field(..., ge=0.0, le=MAX_CANVAS_COORD)
    width: OptionalFiniteCoord = Field(default=None, gt=0.0, le=2000.0)
    height: OptionalFiniteCoord = Field(default=None, gt=0.0, le=2000.0)
    rotation_deg: Optional[FiniteCoord] = Field(default=None, ge=0.0, lt=360.0)
    shape: Optional[TableShape] = None
    purpose: Optional[TablePurpose] = None
    zone_id: OptionalCleanStr = None


class VenueLayoutPutRequest(BaseModel):
    """Atomically persist canvas dimensions, zones, fixtures and table geometry."""

    venue_width: Optional[FiniteCoord] = Field(
        default=None, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD
    )
    venue_height: Optional[FiniteCoord] = Field(
        default=None, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD
    )
    grid_size: Optional[FiniteCoord] = Field(default=None, ge=1.0, le=200.0)
    zones: Optional[list[VenueZone]] = None
    fixtures: Optional[list[VenueFixture]] = None
    tables: Optional[list[LayoutTableGeometryInput]] = None
    enforce_validation: bool = True
    expected_version: Optional[int] = Field(default=None, ge=1)


class VenueLayoutValidateRequest(BaseModel):
    """Dry-run geometry check for a prospective floor plan without persisting it."""

    venue_width: Optional[FiniteCoord] = Field(
        default=None, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD
    )
    venue_height: Optional[FiniteCoord] = Field(
        default=None, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD
    )
    zones: Optional[list[VenueZone]] = None
    fixtures: Optional[list[VenueFixture]] = None
    tables: Optional[list[LayoutTableGeometryInput]] = None


class LayoutValidationResponse(BaseModel):
    """Result of a floor-plan geometry validation pass."""

    is_valid: bool
    error_count: int
    warning_count: int
    issues: list[LayoutIssue] = Field(default_factory=list)


class LayoutSnapshotCreateRequest(BaseModel):
    """Save the event's current floor plan under a restorable name."""

    name: NonEmptyStr
    description: OptionalCleanStr = None


class LayoutSnapshotListResponse(BaseModel):
    """Cursor-paginated list of saved venue layout snapshots."""

    items: list[VenueLayoutSnapshot]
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
    expected_revision: Optional[int] = Field(default=None, ge=1)


class AssignSeatRequest(BaseModel):
    """Chair-level drag-and-drop assignment issued by the interactive venue canvas.

    ``target_table_id = None`` unseats the guest (they return to the unassigned
    panel). ``target_seat_index = None`` places the guest in the lowest free chair
    at the target table. When the requested chair is taken, ``on_occupied`` decides
    whether the two guests swap chairs or the request is rejected.
    """

    guest_id: EntityId
    target_table_id: Optional[EntityId] = None
    target_seat_index: Optional[int] = Field(default=None, ge=0, le=23)
    on_occupied: Literal["swap", "reject"] = "swap"
    lock_after_move: Optional[bool] = None
    expected_revision: Optional[int] = Field(default=None, ge=1)


class LockAssignmentRequest(BaseModel):
    """Request to persist or clear a seat lock on a guest assignment."""

    is_locked: bool
    expected_revision: Optional[int] = Field(default=None, ge=1)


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


# --- Audit History API Schemas ---


class AuditLogListResponse(BaseModel):
    """Cursor-paginated immutable audit log entries for an event."""

    items: list[AuditLogEntry]
    next_cursor: Optional[str] = None
    limit: int


# --- Auth & Collaboration API Schemas (Phase 6) ---


class RegisterRequest(BaseModel):
    email: NonEmptyStr = Field(..., max_length=254)
    display_name: NonEmptyStr = Field(..., max_length=120)
    password: str = Field(..., min_length=8, max_length=256)


class LoginRequest(BaseModel):
    email: NonEmptyStr = Field(..., max_length=254)
    password: str = Field(..., min_length=1, max_length=256)


class AuthSessionResponse(BaseModel):
    user: User
    token: str
    expires_at: datetime


class AuthMeResponse(BaseModel):
    user: User
    auth_enabled: bool = True
    pending_invitations: list[EventInvitation] = Field(default_factory=list)


class AcceptInvitationRequest(BaseModel):
    token: NonEmptyStr


class InviteCreateRequest(BaseModel):
    email: NonEmptyStr = Field(..., max_length=254)
    role: EventRole = EventRole.PLANNER


class InviteCreateResponse(BaseModel):
    invitation: EventInvitation
    invite_token: str


class MemberRoleUpdateRequest(BaseModel):
    role: EventRole


class TransferOwnershipRequest(BaseModel):
    new_owner_user_id: EntityId


class EventMembersResponse(BaseModel):
    items: list[EventMember]


class EventInvitationsResponse(BaseModel):
    items: list[EventInvitation]
