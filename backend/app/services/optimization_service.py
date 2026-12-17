"""Orchestration service connecting EventRepository with SeatingOptimizer."""

from collections import Counter
from typing import Optional
import uuid

from app.db.base import EventRepository
from app.models.api import (
    OptimizePlanRequest,
    OptimizePlanResponse,
    PlanDetailResponse,
)
from app.models.domain import (
    PageResult,
    PlanStatus,
    PlanTrigger,
    RsvpStatus,
    SeatingPlan,
)
from app.optimizer import OptimizationInput, SeatingOptimizer, SolverConfig
from app.optimizer.explain import build_plan_summary, compute_soft_metrics
from app.services.exceptions import DomainValidationError, NotFoundError


class OptimizationService:
    """Loads event data, validates optimizer inputs, runs CP-SAT, and persists valid plans."""

    def __init__(
        self,
        repo: EventRepository,
        optimizer: Optional[SeatingOptimizer] = None,
    ) -> None:
        self._repo = repo
        self._optimizer = optimizer or SeatingOptimizer()

    def generate_plan(
        self, event_id: str, request: OptimizePlanRequest
    ) -> OptimizePlanResponse:
        workspace = self._repo.get_event_workspace(event_id)
        if workspace is None:
            raise NotFoundError(f"Event '{event_id}' not found")

        guest_by_id = {g.guest_id: g for g in workspace.guests}
        guest_ids = set(guest_by_id.keys())
        table_ids = {t.table_id for t in workspace.tables}

        # Resolve previous assignments (explicit payload > previous_plan_id > active_plan for late_rsvp)
        previous_map: dict[str, str] = {}
        locked_map: dict[str, str] = {}

        source_plan_id = request.previous_plan_id
        if source_plan_id is None and request.trigger == PlanTrigger.LATE_RSVP:
            source_plan_id = workspace.event.active_plan_id

        if source_plan_id is not None:
            prev_plan = self._repo.get_plan(event_id, source_plan_id)
            if prev_plan is None:
                raise NotFoundError(
                    f"Previous plan '{source_plan_id}' not found for event '{event_id}'"
                )
            prev_assignments = self._collect_all(
                lambda c: self._repo.list_plan_assignments(
                    event_id, source_plan_id, limit=500, cursor=c
                )
            )
            for item in prev_assignments:
                guest = guest_by_id.get(item.guest_id)
                if (
                    guest is not None
                    and guest.rsvp_status == RsvpStatus.CONFIRMED
                    and item.table_id in table_ids
                ):
                    previous_map[item.guest_id] = item.table_id
                    if item.is_locked:
                        locked_map[item.guest_id] = item.table_id

        # Explicit previous_assignments are soft preferences (is_locked defaults to False)
        for item in request.previous_assignments:
            guest = guest_by_id.get(item.guest_id)
            if guest is None:
                raise DomainValidationError(
                    f"previous_assignments references unknown guest '{item.guest_id}'"
                )
            if item.table_id not in table_ids:
                raise DomainValidationError(
                    f"previous_assignments references unknown table '{item.table_id}'"
                )
            if item.is_locked and guest.rsvp_status != RsvpStatus.CONFIRMED:
                raise DomainValidationError(
                    f"Cannot lock guest '{guest.name}' with RSVP status "
                    f"'{guest.rsvp_status.value}'; only confirmed guests can hold locked seats."
                )
            previous_map[item.guest_id] = item.table_id
            if item.is_locked:
                locked_map[item.guest_id] = item.table_id

        # Explicit locked_assignments are hard constraints (only CONFIRMED guests allowed)
        for item in request.locked_assignments:
            guest = guest_by_id.get(item.guest_id)
            if guest is None:
                raise DomainValidationError(
                    f"locked_assignments references unknown guest '{item.guest_id}'"
                )
            if item.table_id not in table_ids:
                raise DomainValidationError(
                    f"locked_assignments references unknown table '{item.table_id}'"
                )
            if item.is_locked:
                if guest.rsvp_status != RsvpStatus.CONFIRMED:
                    raise DomainValidationError(
                        f"Cannot lock guest '{guest.name}' with RSVP status "
                        f"'{guest.rsvp_status.value}'; only confirmed guests can hold locked seats."
                    )
                locked_map[item.guest_id] = item.table_id
            else:
                locked_map.pop(item.guest_id, None)

        plan_id = str(uuid.uuid4())
        problem = OptimizationInput(
            event=workspace.event,
            tables=workspace.tables,
            guests=workspace.guests,
            conflicts=workspace.conflicts,
            locked_assignments=locked_map,
            previous_assignments=previous_map,
        )
        config = SolverConfig(
            time_limit_sec=request.time_limit_sec,
            random_seed=request.random_seed,
            num_search_workers=request.num_search_workers,
            trigger=request.trigger,
            weights=request.weights,
        )

        output = self._optimizer.optimize(problem, config, plan_id=plan_id)

        persisted = False
        saved_plan: Optional[SeatingPlan] = None

        # Never persist INFEASIBLE, UNKNOWN, or MODEL_INVALID plans
        if request.persist and output.status in (PlanStatus.OPTIMAL, PlanStatus.FEASIBLE):
            existing_plans = self._collect_all(
                lambda c: self._repo.list_plans(event_id, limit=500, cursor=c)
            )
            next_version = (
                max((p.version for p in existing_plans), default=0) + 1
            )
            plan_obj = SeatingPlan(
                plan_id=plan_id,
                event_id=event_id,
                version=next_version,
                trigger=request.trigger,
                status=output.status,
                objective_score=output.objective_score,
                satisfaction_pct=output.satisfaction_pct,
                churn_count=output.summary.churn_count,
                assignment_count=len(output.assignments),
                metrics={
                    "execution_time_ms": output.summary.execution_time_ms,
                    "occupancy_pct": output.summary.occupancy_pct,
                    "tables_used": float(output.summary.tables_used),
                    "num_variables": float(output.summary.num_variables),
                    "num_constraints": float(output.summary.num_constraints),
                    "optimality_proven": 1.0 if output.summary.optimality_proven else 0.0,
                    "group_cohesion_pct": output.summary.group_cohesion_pct,
                    "group_split_count": float(output.summary.group_split_count),
                    "elderly_comfort_pct": output.summary.elderly_comfort_pct,
                    "stability_pct": output.summary.stability_pct,
                    "recomputed_objective_score": (
                        output.summary.recomputed_objective_score
                        if output.summary.recomputed_objective_score is not None
                        else 0.0
                    ),
                },
                diagnostics=output.diagnostics,
            )
            saved_plan = self._repo.save_plan_and_assignments(
                plan_obj, output.assignments
            )
            updated_event = workspace.event.model_copy(
                update={"active_plan_id": saved_plan.plan_id}
            )
            self._repo.update_event(updated_event)
            persisted = True

        return OptimizePlanResponse(
            status=output.status,
            persisted=persisted,
            plan=saved_plan,
            assignments=output.assignments,
            summary=output.summary,
            diagnostics=[d.model_dump() for d in output.diagnostics],
        )

    def list_plans(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[SeatingPlan]:
        if self._repo.get_event(event_id) is None:
            raise NotFoundError(f"Event '{event_id}' not found")
        try:
            return self._repo.list_plans(event_id, limit=limit, cursor=cursor)
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

    def get_plan_detail(self, event_id: str, plan_id: str) -> PlanDetailResponse:
        workspace = self._repo.get_event_workspace(event_id)
        if workspace is None:
            raise NotFoundError(f"Event '{event_id}' not found")
        plan = self._repo.get_plan(event_id, plan_id)
        if plan is None:
            raise NotFoundError(f"Plan '{plan_id}' not found for event '{event_id}'")

        assignments = self._collect_all(
            lambda c: self._repo.list_plan_assignments(
                event_id, plan_id, limit=500, cursor=c
            )
        )
        confirmed_guests = [
            g for g in workspace.guests if g.rsvp_status == RsvpStatus.CONFIRMED
        ]
        table_counts = Counter(a.table_id for a in assignments)
        guest_to_table = {a.guest_id: a.table_id for a in assignments}
        prev_map = {
            a.guest_id: a.changed_from_table_id or a.table_id
            for a in assignments
            if plan.trigger == PlanTrigger.LATE_RSVP
        }
        from app.models.domain import OptimizerWeights

        soft_metrics = compute_soft_metrics(
            tables=workspace.tables,
            zones=workspace.event.zones,
            confirmed_guests=confirmed_guests,
            guest_to_table=guest_to_table,
            previous_assignments=prev_map,
            weights=OptimizerWeights(),
        )
        summary = build_plan_summary(
            tables=workspace.tables,
            confirmed_count=len(confirmed_guests),
            assigned_count=len(assignments),
            table_counts=table_counts,
            solver_status=plan.status,
            objective_score=plan.objective_score,
            recomputed_objective_score=plan.metrics.get(
                "recomputed_objective_score", plan.objective_score
            ),
            group_cohesion_pct=plan.metrics.get(
                "group_cohesion_pct", soft_metrics.group_cohesion_pct
            ),
            group_split_count=int(
                plan.metrics.get("group_split_count", soft_metrics.group_split_count)
            ),
            elderly_comfort_pct=plan.metrics.get(
                "elderly_comfort_pct", soft_metrics.elderly_comfort_pct
            ),
            stability_pct=plan.metrics.get("stability_pct", soft_metrics.stability_pct),
            execution_time_ms=plan.metrics.get("execution_time_ms", 0.0),
            optimality_proven=plan.status == PlanStatus.OPTIMAL,
            num_variables=int(plan.metrics.get("num_variables", 0)),
            num_constraints=int(plan.metrics.get("num_constraints", 0)),
            churn_count=plan.churn_count,
        )
        return PlanDetailResponse(
            plan=plan,
            assignments=assignments,
            summary=summary,
        )

    @staticmethod
    def _collect_all(fetch_page) -> list:
        items = []
        cursor: Optional[str] = None
        while True:
            page = fetch_page(cursor)
            items.extend(page.items)
            if page.next_cursor is None:
                break
            cursor = page.next_cursor
        return items
