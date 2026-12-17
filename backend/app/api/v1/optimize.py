"""Seating optimization and plan retrieval endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_optimization_service
from app.config import Settings, get_settings
from app.models.api import (
    OptimizePlanRequest,
    OptimizePlanResponse,
    PlanDetailResponse,
    PlanListResponse,
)
from app.models.domain import EntityId
from app.services.optimization_service import OptimizationService

router = APIRouter(prefix="/events/{event_id}", tags=["optimize"])


@router.post("/optimize", response_model=OptimizePlanResponse)
def optimize_seating_plan(
    event_id: EntityId,
    payload: OptimizePlanRequest = OptimizePlanRequest(),
    service: OptimizationService = Depends(get_optimization_service),
) -> OptimizePlanResponse:
    """Generate a constraint-validated seating plan using OR-Tools CP-SAT."""
    return service.generate_plan(event_id, payload)


@router.get("/plans", response_model=PlanListResponse)
def list_seating_plans(
    event_id: EntityId,
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    cursor: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
    service: OptimizationService = Depends(get_optimization_service),
) -> PlanListResponse:
    """List persisted seating plans for an event."""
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
    service: OptimizationService = Depends(get_optimization_service),
) -> PlanDetailResponse:
    """Retrieve a persisted seating plan with all individual SeatAssignment records."""
    return service.get_plan_detail(event_id, plan_id)
