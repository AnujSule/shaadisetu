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


EntityId = Annotated[str, BeforeValidator(_validate_uuid)]
NonEmptyStr = Annotated[str, BeforeValidator(_strip_non_empty)]
OptionalCleanStr = Annotated[Optional[str], BeforeValidator(_strip_optional)]
IsoDateStr = Annotated[str, BeforeValidator(_validate_iso_date)]
FiniteCoord = Annotated[float, BeforeValidator(_validate_finite)]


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


class Event(BaseModel):
    """Root wedding event container."""

    event_id: EntityId = Field(default_factory=lambda: str(uuid.uuid4()))
    name: NonEmptyStr
    date: IsoDateStr
    venue_name: NonEmptyStr
    status: NonEmptyStr = "draft"
    active_plan_id: Optional[EntityId] = None
    zones: list[VenueZone] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_unique_zone_ids(self) -> "Event":
        seen: set[str] = set()
        for zone in self.zones:
            if zone.zone_id in seen:
                raise ValueError(f"Duplicate zone_id '{zone.zone_id}' in event zones")
            seen.add(zone.zone_id)
        return self


class VenueTable(BaseModel):
    """Seating table placed on the venue floor plan."""

    table_id: EntityId = Field(default_factory=lambda: str(uuid.uuid4()))
    event_id: EntityId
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


class EventWorkspace(BaseModel):
    """Aggregated workspace snapshot for an event."""

    event: Event
    tables: list[VenueTable] = Field(default_factory=list)
    guests: list[Guest] = Field(default_factory=list)
    conflicts: list[GuestConflict] = Field(default_factory=list)
    active_plan: Optional[SeatingPlan] = None
    active_assignments: list[SeatAssignment] = Field(default_factory=list)
