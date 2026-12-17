"""Internal typed contracts for the CP-SAT seating optimizer."""

from dataclasses import dataclass, field
from typing import Optional

from app.models.domain import (
    DiagnosticItem,
    Event,
    Guest,
    GuestConflict,
    OptimizerWeights,
    PlanStatus,
    PlanTrigger,
    SeatAssignment,
    SeatingPlanSummary,
    VenueTable,
)


@dataclass(frozen=True)
class SolverConfig:
    """Configuration options passed to the CP-SAT solver."""

    time_limit_sec: float = 10.0
    random_seed: Optional[int] = 42
    num_search_workers: int = 1
    trigger: PlanTrigger = PlanTrigger.INITIAL
    weights: OptimizerWeights = field(default_factory=OptimizerWeights)


@dataclass(frozen=True)
class OptimizationInput:
    """Self-contained problem instance for the seating optimizer."""

    event: Event
    tables: list[VenueTable]
    guests: list[Guest]
    conflicts: list[GuestConflict]
    locked_assignments: dict[str, str] = field(default_factory=dict)
    previous_assignments: dict[str, str] = field(default_factory=dict)


@dataclass
class OptimizationOutput:
    """Complete result returned by SeatingOptimizer.optimize()."""

    status: PlanStatus
    assignments: list[SeatAssignment]
    summary: SeatingPlanSummary
    diagnostics: list[DiagnosticItem]
    objective_score: Optional[float]
    satisfaction_pct: float
