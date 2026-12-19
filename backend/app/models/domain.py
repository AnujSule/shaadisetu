"""Domain models for ShaadiSetu wedding seating optimization."""

from datetime import date as dt_date
from datetime import datetime, timezone
from enum import Enum
import math
from typing import Annotated, Generic, Optional, TypeVar
import uuid

from pydantic import BaseModel, BeforeValidator, Field, model_validator

T = TypeVar("T")


def _validate_uuid(value: object) -> str:
    """Validate and normalize an identifier as a canonical UUID string."""
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, str):
        stripped = value.strip()
        try:
            return str(uuid.UUID(stripped))
        except ValueError as exc:
            raise ValueError(f"Must be a valid UUID, got '{value}'") from exc
    raise ValueError(f"Must be a valid UUID string, got {type(value).__name__}")


def _strip_non_empty(value: object) -> str:
    """Ensure text fields are non-empty after stripping whitespace."""
    if not isinstance(value, str):
        raise ValueError("Value must be a string")
    stripped = value.strip()
    if not stripped:
        raise ValueError("Value must not be empty or whitespace")
    return stripped


def _strip_optional(value: object) -> Optional[str]:
    """Normalize blank optional strings to None."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Value must be a string or None")
    stripped = value.strip()
    return stripped or None


def _validate_iso_date(value: object) -> str:
    """Validate ISO YYYY-MM-DD wedding date."""
    if isinstance(value, dt_date) and not isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str):
        stripped = value.strip()
        try:
            return dt_date.fromisoformat(stripped).isoformat()
        except ValueError as exc:
            raise ValueError(f"Date must be ISO YYYY-MM-DD format, got '{value}'") from exc
    raise ValueError("Date must be an ISO YYYY-MM-DD string")


def _validate_finite(value: object) -> float:
    """Ensure numeric coordinates are finite floats."""
    num = float(value)  # type: ignore[arg-type]
    if not math.isfinite(num):
        raise ValueError("Coordinate must be a finite number")
    return num


def _validate_optional_finite(value: object) -> Optional[float]:
    """Allow ``None`` for optional geometry fields, otherwise require a finite float."""
    if value is None:
        return None
    return _validate_finite(value)


EntityId = Annotated[str, BeforeValidator(_validate_uuid)]
NonEmptyStr = Annotated[str, BeforeValidator(_strip_non_empty)]
OptionalCleanStr = Annotated[Optional[str], BeforeValidator(_strip_optional)]
IsoDateStr = Annotated[str, BeforeValidator(_validate_iso_date)]
FiniteCoord = Annotated[float, BeforeValidator(_validate_finite)]
OptionalFiniteCoord = Annotated[Optional[float], BeforeValidator(_validate_optional_finite)]

# Canvas coordinate space bounds shared by venue dimensions, zones, fixtures and tables.
MAX_CANVAS_COORD = 5000.0
MIN_VENUE_DIMENSION = 200.0


class Side(str, Enum):
    BRIDE = "bride"
    GROOM = "groom"
    MUTUAL = "mutual"


class RsvpStatus(str, Enum):
    CONFIRMED = "confirmed"
    PENDING = "pending"
    LATE_RSVP = "late_rsvp"
    DECLINED = "declined"


class TableShape(str, Enum):
    ROUND = "round"
    RECT = "rect"
    SQUARE = "square"
    OVAL = "oval"


class TablePurpose(str, Enum):
    """Special-purpose classification used for visual distinction on the venue canvas."""

    STANDARD = "standard"
    HEAD = "head"
    SWEETHEART = "sweetheart"
    VIP = "vip"
    FAMILY = "family"
    KIDS = "kids"
    ELDERS = "elders"
    STAFF = "staff"


class FixtureKind(str, Enum):
    """Non-seating venue element rendered on the top-down floor plan."""

    WALL = "wall"
    ENTRANCE = "entrance"
    EXIT = "exit"
    STAGE = "stage"
    MANDAP = "mandap"
    DANCE_FLOOR = "dance_floor"
    BUFFET = "buffet"
    BAR = "bar"
    PATHWAY = "pathway"
    PILLAR = "pillar"
    RESTROOM = "restroom"
    GIFT_TABLE = "gift_table"
    DJ_BOOTH = "dj_booth"
    OBSTACLE = "obstacle"


def default_table_footprint(shape: TableShape, capacity: int) -> tuple[float, float]:
    """Derive a sensible default top-down footprint (width, height) in canvas units.

    Used whenever a table has no explicit ``width``/``height`` so that legacy tables
    and bulk-imported floor plans still render at a plausible scale on the canvas.
    """
    seats = max(1, min(capacity, 24))
    if shape == TableShape.RECT:
        return (round(70.0 + 13.0 * seats, 2), 90.0)
    if shape == TableShape.OVAL:
        return (round(70.0 + 10.0 * seats, 2), 100.0)
    diameter = round(max(80.0, 56.0 + 6.0 * seats), 2)
    return (diameter, diameter)


class PlanTrigger(str, Enum):
    INITIAL = "initial"
    LATE_RSVP = "late_rsvp"
    MANUAL_EDIT = "manual_edit"


class PlanStatus(str, Enum):
    OPTIMAL = "optimal"
    FEASIBLE = "feasible"
    INFEASIBLE = "infeasible"
    UNKNOWN = "unknown"
    MODEL_INVALID = "model_invalid"


class VenueZone(BaseModel):
    """Physical zone inside the wedding venue floor plan."""

    zone_id: NonEmptyStr
    name: NonEmptyStr
    is_warm: bool = True
    near_draught: bool = False
    near_stage: bool = False
    is_accessible_route: bool = True
    x: FiniteCoord = Field(default=0.0, ge=0.0, le=5000.0)
    y: FiniteCoord = Field(default=0.0, ge=0.0, le=5000.0)
    width: FiniteCoord = Field(default=200.0, gt=0.0, le=5000.0)
    height: FiniteCoord = Field(default=200.0, gt=0.0, le=5000.0)


class VenueFixture(BaseModel):
    """Non-seating venue element (wall, stage, dance floor, buffet, pathway, obstacle).

    Geometry uses the same top-down canvas coordinate space as ``VenueZone`` and
    ``VenueTable``: ``x``/``y`` is the top-left corner of the un-rotated rectangle,
    and ``rotation_deg`` rotates it clockwise about its own centre.
    """

    fixture_id: NonEmptyStr
    kind: FixtureKind
    label: NonEmptyStr
    x: FiniteCoord = Field(default=0.0, ge=0.0, le=MAX_CANVAS_COORD)
    y: FiniteCoord = Field(default=0.0, ge=0.0, le=MAX_CANVAS_COORD)
    width: FiniteCoord = Field(default=120.0, gt=0.0, le=MAX_CANVAS_COORD)
    height: FiniteCoord = Field(default=120.0, gt=0.0, le=MAX_CANVAS_COORD)
    rotation_deg: FiniteCoord = Field(default=0.0, ge=0.0, lt=360.0)
    is_blocking: bool = True
    notes: OptionalCleanStr = None


class EventRole(str, Enum):
    """Event-level collaboration role governing authorization."""

    OWNER = "owner"
    ADMIN = "admin"
    PLANNER = "planner"
    VIEWER = "viewer"


class InvitationStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"
    EXPIRED = "expired"


class Event(BaseModel):
    """Root wedding event container."""

    event_id: EntityId = Field(default_factory=lambda: str(uuid.uuid4()))
    name: NonEmptyStr
    date: IsoDateStr
    venue_name: NonEmptyStr
    status: NonEmptyStr = "draft"
    owner_user_id: Optional[EntityId] = None
    active_plan_id: Optional[EntityId] = None
    zones: list[VenueZone] = Field(default_factory=list)
    fixtures: list[VenueFixture] = Field(default_factory=list)
    venue_width: FiniteCoord = Field(default=1200.0, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD)
    venue_height: FiniteCoord = Field(default=820.0, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD)
    grid_size: FiniteCoord = Field(default=10.0, ge=1.0, le=200.0)
    version: int = Field(default=1, ge=1)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_unique_zone_ids(self) -> "Event":
        seen: set[str] = set()
        for zone in self.zones:
            if zone.zone_id in seen:
                raise ValueError(f"Duplicate zone_id '{zone.zone_id}' in event zones")
            seen.add(zone.zone_id)
        seen_fixtures: set[str] = set()
        for fixture in self.fixtures:
            if fixture.fixture_id in seen_fixtures:
                raise ValueError(
                    f"Duplicate fixture_id '{fixture.fixture_id}' in event fixtures"
                )
            seen_fixtures.add(fixture.fixture_id)
        return self


class VenueTable(BaseModel):
    """Seating table placed on the venue floor plan."""

    table_id: EntityId = Field(default_factory=lambda: str(uuid.uuid4()))
    event_id: EntityId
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

    @model_validator(mode="after")
    def fill_default_footprint(self) -> "VenueTable":
        """Guarantee concrete canvas dimensions so clients never have to guess them."""
        default_w, default_h = default_table_footprint(self.shape, self.capacity)
        if self.width is None:
            self.width = default_w
        if self.height is None:
            self.height = default_h
        return self


class Guest(BaseModel):
    """Wedding attendee with grouping, RSVP, dietary, and accessibility attributes."""

    guest_id: EntityId = Field(default_factory=lambda: str(uuid.uuid4()))
    event_id: EntityId
    name: NonEmptyStr
    side: Side = Side.MUTUAL
    group_id: NonEmptyStr
    rsvp_status: RsvpStatus = RsvpStatus.CONFIRMED
    is_elderly: bool = False
    needs_wheelchair: bool = False
    vip_tier: int = Field(default=0, ge=0, le=3)
    meal_tag: OptionalCleanStr = None
    notes: OptionalCleanStr = None


class GuestConflict(BaseModel):
    """Symmetric pair of guests who must not be seated at the same table."""

    conflict_id: EntityId = Field(default_factory=lambda: str(uuid.uuid4()))
    event_id: EntityId
    guest_a_id: EntityId
    guest_b_id: EntityId
    reason: OptionalCleanStr = None

    @model_validator(mode="after")
    def validate_distinct_and_canonical(self) -> "GuestConflict":
        if self.guest_a_id == self.guest_b_id:
            raise ValueError("guest_a_id and guest_b_id must refer to distinct guests")
        if self.guest_a_id > self.guest_b_id:
            self.guest_a_id, self.guest_b_id = self.guest_b_id, self.guest_a_id
        return self


class DiagnosticItem(BaseModel):
    """Structured feasibility diagnostic or constraint warning."""

    code: NonEmptyStr
    severity: str = Field(default="error", pattern="^(error|warning|info)$")
    message: NonEmptyStr
    details: dict[str, object] = Field(default_factory=dict)


class SeatingPlan(BaseModel):
    """Plan metadata record (assignments stored as separate SeatAssignment items)."""

    plan_id: EntityId = Field(default_factory=lambda: str(uuid.uuid4()))
    event_id: EntityId
    version: int = Field(..., ge=1)
    revision: int = Field(default=1, ge=1)
    baseline_plan_id: Optional[EntityId] = None
    baseline_revision: Optional[int] = Field(default=None, ge=1)
    trigger: PlanTrigger = PlanTrigger.INITIAL
    status: PlanStatus
    objective_score: Optional[float] = None
    satisfaction_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    churn_count: int = Field(default=0, ge=0)
    assignment_count: int = Field(default=0, ge=0)
    metrics: dict[str, float] = Field(default_factory=dict)
    diagnostics: list[DiagnosticItem] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SeatAssignment(BaseModel):
    """Individual seat assignment record for a guest within a seating plan."""

    plan_id: EntityId
    event_id: EntityId
    guest_id: EntityId
    table_id: EntityId
    seat_index: int = Field(..., ge=0)
    is_locked: bool = False
    is_manual: bool = False
    changed_from_table_id: Optional[EntityId] = None
    reasons: list[str] = Field(default_factory=list)
    soft_penalties: list[str] = Field(default_factory=list)


class OptimizerWeights(BaseModel):
    """Configurable integer weights for CP-SAT soft objective terms."""

    group_split_weight: int = Field(default=100, ge=0, le=10000)
    elderly_comfort_weight: int = Field(default=35, ge=0, le=10000)
    occupancy_imbalance_weight: int = Field(default=10, ge=0, le=10000)
    side_cohesion_weight: int = Field(default=5, ge=0, le=10000)
    churn_weight: int = Field(default=80, ge=0, le=10000)


class TableOccupancy(BaseModel):
    """Per-table seat utilization statistics in a seating plan."""

    table_id: EntityId
    label: str
    capacity: int
    assigned_count: int
    utilization_pct: float


class SeatingPlanSummary(BaseModel):
    """Structured summary metrics for a seating optimization run.

    Group cohesion metric definition:
      For each non-singleton confirmed group k (size n_k >= 2), let m_k be the
      largest subgroup seated together at any single table. Group cohesion is
      c_k = (m_k - 1) / (n_k - 1) in [0, 1]. ``group_cohesion_pct`` is the
      unweighted arithmetic mean of c_k * 100 across all groups with n_k >= 2
      (100.0 if no multi-member groups exist). Singleton groups cannot split and
      are excluded. Note: if a group exceeds max single-table capacity, 100%
      cohesion is physically unattainable, and c_k depends only on the largest
      subgroup m_k; ``group_split_count`` reports total extra table splits.
    """

    total_confirmed_guests: int
    assigned_guests: int
    unassigned_guests: int
    tables_used: int
    total_tables: int
    total_available_seats: int
    occupancy_pct: float
    table_occupancies: list[TableOccupancy] = Field(default_factory=list)
    solver_status: PlanStatus
    objective_score: Optional[float] = None
    recomputed_objective_score: Optional[float] = None
    group_cohesion_pct: float = 100.0
    group_split_count: int = 0
    elderly_comfort_pct: float = 100.0
    stability_pct: float = 100.0
    execution_time_ms: float = 0.0
    optimality_proven: bool = False
    num_variables: int = 0
    num_constraints: int = 0
    churn_count: int = 0


class VenueLayoutSnapshot(BaseModel):
    """Named, restorable capture of the complete venue floor plan geometry."""

    snapshot_id: EntityId = Field(default_factory=lambda: str(uuid.uuid4()))
    event_id: EntityId
    name: NonEmptyStr
    description: OptionalCleanStr = None
    venue_width: FiniteCoord = Field(default=1200.0, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD)
    venue_height: FiniteCoord = Field(default=820.0, ge=MIN_VENUE_DIMENSION, le=MAX_CANVAS_COORD)
    grid_size: FiniteCoord = Field(default=10.0, ge=1.0, le=200.0)
    zones: list[VenueZone] = Field(default_factory=list)
    fixtures: list[VenueFixture] = Field(default_factory=list)
    tables: list[VenueTable] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class GuestFilter(BaseModel):
    """Query filter criteria for guest listing."""

    search: OptionalCleanStr = None
    group_id: OptionalCleanStr = None
    rsvp_status: Optional[RsvpStatus] = None
    side: Optional[Side] = None
    is_elderly: Optional[bool] = None
    needs_wheelchair: Optional[bool] = None
    meal_tag: OptionalCleanStr = None


class PageResult(BaseModel, Generic[T]):
    """Cursor-paginated query response compatible with DynamoDB LastEvaluatedKey."""

    items: list[T]
    next_cursor: Optional[str] = None
    limit: int


class User(BaseModel):
    """Registered organizer account (never exposes password_hash)."""

    user_id: EntityId = Field(default_factory=lambda: str(uuid.uuid4()))
    email: NonEmptyStr
    display_name: NonEmptyStr
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class UserSession(BaseModel):
    """Server-side opaque session record keyed by SHA-256 token hash."""

    token_hash: NonEmptyStr
    user_id: EntityId
    user_agent: OptionalCleanStr = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    last_seen_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    revoked_at: Optional[datetime] = None


class EventMember(BaseModel):
    """Event-level membership and role assignment."""

    event_id: EntityId
    user_id: EntityId
    role: EventRole
    email: Optional[str] = None
    display_name: Optional[str] = None
    invited_by_user_id: Optional[EntityId] = None
    joined_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EventInvitation(BaseModel):
    """Pending or completed invitation for a collaborator to join an event."""

    invitation_id: EntityId = Field(default_factory=lambda: str(uuid.uuid4()))
    event_id: EntityId
    event_name: Optional[str] = None
    email: NonEmptyStr
    role: EventRole
    invited_by_user_id: EntityId
    invited_by_name: Optional[str] = None
    status: InvitationStatus = InvitationStatus.PENDING
    expires_at: datetime
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    accepted_by_user_id: Optional[EntityId] = None
    accepted_at: Optional[datetime] = None


class AuditLogEntry(BaseModel):
    """Immutable audit record tracking state-changing operations per event."""

    audit_id: EntityId = Field(default_factory=lambda: str(uuid.uuid4()))
    event_id: EntityId
    entity_type: NonEmptyStr
    entity_id: NonEmptyStr
    action: NonEmptyStr
    actor: NonEmptyStr = "system"
    actor_user_id: Optional[EntityId] = None
    summary: NonEmptyStr
    details: dict[str, object] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EventWorkspace(BaseModel):
    """Aggregated workspace snapshot for an event."""

    event: Event
    tables: list[VenueTable] = Field(default_factory=list)
    guests: list[Guest] = Field(default_factory=list)
    conflicts: list[GuestConflict] = Field(default_factory=list)
    active_plan: Optional[SeatingPlan] = None
    active_assignments: list[SeatAssignment] = Field(default_factory=list)
