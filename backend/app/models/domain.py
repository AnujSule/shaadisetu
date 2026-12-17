"""Domain models for ShaadiSetu wedding seating optimization."""

from datetime import datetime, timezone
from enum import Enum
from typing import Generic, Optional, TypeVar

from pydantic import BaseModel, Field, model_validator

T = TypeVar("T")


class Side(str, Enum):
    BRIDE = "bride"
    GROOM = "groom"
    MUTUAL = "mutual"


class RsvpStatus(str, Enum):
    CONFIRMED = "confirmed"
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


class VenueZone(BaseModel):
    """Physical zone inside the wedding venue floor plan."""

    zone_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    is_warm: bool = True
    near_draught: bool = False
    near_stage: bool = False
    is_accessible_route: bool = True
    x: float = 0.0
    y: float = 0.0
    width: float = Field(default=200.0, gt=0)
    height: float = Field(default=200.0, gt=0)


class Event(BaseModel):
    """Root wedding event container."""

    event_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    date: str = Field(..., min_length=1)
    venue_name: str = Field(..., min_length=1)
    status: str = "draft"
    active_plan_id: Optional[str] = None
    zones: list[VenueZone] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class VenueTable(BaseModel):
    """Seating table placed on the venue floor plan."""

    table_id: str = Field(..., min_length=1)
    event_id: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    capacity: int = Field(..., ge=1, le=30)
    shape: TableShape = TableShape.ROUND
    x: float = 0.0
    y: float = 0.0
    zone_id: Optional[str] = None
    is_wheelchair_accessible: bool = False
    is_warm_comfort: bool = True
    away_from_draughts: bool = True
    vip_priority: int = Field(default=0, ge=0, le=10)


class Guest(BaseModel):
    """Wedding attendee with grouping, RSVP, and accessibility attributes."""

    guest_id: str = Field(..., min_length=1)
    event_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    side: Side = Side.MUTUAL
    group_id: str = Field(..., min_length=1)
    rsvp_status: RsvpStatus = RsvpStatus.CONFIRMED
    is_elderly: bool = False
    needs_wheelchair: bool = False
    vip_tier: int = Field(default=0, ge=0, le=3)
    meal_tag: Optional[str] = None
    notes: Optional[str] = None


class GuestConflict(BaseModel):
    """Symmetric pair of guests who must not be seated at the same table."""

    conflict_id: str = Field(..., min_length=1)
    event_id: str = Field(..., min_length=1)
    guest_a_id: str = Field(..., min_length=1)
    guest_b_id: str = Field(..., min_length=1)
    reason: Optional[str] = None

    @model_validator(mode="after")
    def validate_distinct_and_canonical(self) -> "GuestConflict":
        if self.guest_a_id == self.guest_b_id:
            raise ValueError("guest_a_id and guest_b_id must refer to distinct guests")
        if self.guest_a_id > self.guest_b_id:
            self.guest_a_id, self.guest_b_id = self.guest_b_id, self.guest_a_id
        return self


class DiagnosticItem(BaseModel):
    """Structured feasibility diagnostic or constraint warning."""

    code: str = Field(..., min_length=1)
    severity: str = Field(default="error", pattern="^(error|warning|info)$")
    message: str = Field(..., min_length=1)
    details: dict[str, object] = Field(default_factory=dict)


class SeatingPlan(BaseModel):
    """Plan metadata record (assignments stored as separate SeatAssignment items)."""

    plan_id: str = Field(..., min_length=1)
    event_id: str = Field(..., min_length=1)
    version: int = Field(..., ge=1)
    trigger: PlanTrigger = PlanTrigger.INITIAL
    status: PlanStatus
    objective_score: Optional[float] = None
    satisfaction_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    churn_count: int = Field(default=0, ge=0)
    assignment_count: int = Field(default=0, ge=0)
    metrics: dict[str, float] = Field(default_factory=dict)
    diagnostics: list[DiagnosticItem] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SeatAssignment(BaseModel):
    """Individual seat assignment record for a guest within a seating plan."""

    plan_id: str = Field(..., min_length=1)
    event_id: str = Field(..., min_length=1)
    guest_id: str = Field(..., min_length=1)
    table_id: str = Field(..., min_length=1)
    seat_index: int = Field(..., ge=0)
    is_locked: bool = False
    changed_from_table_id: Optional[str] = None
    reasons: list[str] = Field(default_factory=list)
    soft_penalties: list[str] = Field(default_factory=list)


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
