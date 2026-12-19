"""Seating optimization, activation, manual reassignment, locking, and comparison endpoints."""

from typing import Optional

from fastapi import APIRouter, Body, Depends, Query

from app.api.v1.deps import (
    get_optimization_service,
    require_event_planner,
    require_event_viewer,
)
from app.config import Settings, get_settings
from app.models.api import (
    ActivatePlanResponse,
    AssignSeatRequest,
    LockAssignmentRequest,
    MoveGuestRequest,
    OptimizePlanRequest,
    OptimizePlanResponse,
    PlanComparisonResponse,
    PlanDetailResponse,
    PlanListResponse,
)
from app.models.domain import EntityId, EventRole, SeatAssignment
from app.services.optimization_service import OptimizationService

router = APIRouter(prefix="/events/{event_id}", tags=["optimize"])


@router.post("/optimize", response_model=OptimizePlanResponse)
def optimize_seating_plan(
    event_id: EntityId,
    payload: OptimizePlanRequest = Body(default_factory=OptimizePlanRequest),
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: OptimizationService = Depends(get_optimization_service),
) -> OptimizePlanResponse:
    """Generate a constraint-validated seating plan using OR-Tools CP-SAT (planner+)."""
    return service.generate_plan(event_id, payload)


@router.get("/plans", response_model=PlanListResponse)
def list_seating_plans(
    event_id: EntityId,
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    cursor: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
    _role: Optional[EventRole] = Depends(require_event_viewer),
    service: OptimizationService = Depends(get_optimization_service),
) -> PlanListResponse:
    """List persisted seating plans for an event (viewer+)."""
    page = service.list_plans(
        event_id,
        limit=limit or settings.default_page_limit,
        cursor=cursor,
    )
    return PlanListResponse(items=page.items, next_cursor=page.next_cursor, limit=page.limit)


@router.get("/plans/{plan_id}", response_model=PlanDetailResponse)
def get_seating_plan_detail(
    event_id: EntityId,
    plan_id: EntityId,
    _role: Optional[EventRole] = Depends(require_event_viewer),
    service: OptimizationService = Depends(get_optimization_service),
) -> PlanDetailResponse:
    """Retrieve a persisted seating plan with all individual SeatAssignment records (viewer+)."""
    return service.get_plan_detail(event_id, plan_id)


@router.post("/plans/{plan_id}/activate", response_model=ActivatePlanResponse)
def activate_seating_plan(
    event_id: EntityId,
    plan_id: EntityId,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: OptimizationService = Depends(get_optimization_service),
) -> ActivatePlanResponse:
    """Explicitly promote a validated candidate seating plan to active_plan_id (planner+)."""
    return service.activate_plan(event_id, plan_id)


@router.patch("/plans/{plan_id}/move", response_model=PlanDetailResponse)
def move_guest_in_plan(
    event_id: EntityId,
    plan_id: EntityId,
    payload: MoveGuestRequest,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: OptimizationService = Depends(get_optimization_service),
) -> PlanDetailResponse:
    """Manually move a confirmed guest to another table (planner+)."""
    return service.move_guest(event_id, plan_id, payload)


@router.patch("/plans/{plan_id}/seat", response_model=PlanDetailResponse)
def assign_guest_seat(
    event_id: EntityId,
    plan_id: EntityId,
    payload: AssignSeatRequest,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: OptimizationService = Depends(get_optimization_service),
) -> PlanDetailResponse:
    """Chair-level drag-and-drop assignment, swap, or unseat (planner+)."""
    return service.assign_seat(event_id, plan_id, payload)


@router.patch(
    "/plans/{plan_id}/assignments/{guest_id}/lock",
    response_model=SeatAssignment,
)
def lock_or_unlock_assignment(
    event_id: EntityId,
    plan_id: EntityId,
    guest_id: EntityId,
    payload: LockAssignmentRequest,
    _role: Optional[EventRole] = Depends(require_event_planner),
    service: OptimizationService = Depends(get_optimization_service),
) -> SeatAssignment:
    """Persistently lock or unlock a guest's seat assignment within a plan (planner+)."""
    return service.set_assignment_lock(event_id, plan_id, guest_id, payload)


@router.get("/plans/{plan_id}/compare", response_model=PlanComparisonResponse)
def compare_seating_plans(
    event_id: EntityId,
    plan_id: EntityId,
    baseline_plan_id: Optional[EntityId] = Query(default=None),
    _role: Optional[EventRole] = Depends(require_event_viewer),
    service: OptimizationService = Depends(get_optimization_service),
) -> PlanComparisonResponse:
    """Compare a candidate plan against a baseline plan on the backend (viewer+)."""
    return service.compare_plans(event_id, plan_id, baseline_plan_id=baseline_plan_id)
