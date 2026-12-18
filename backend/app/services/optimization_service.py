"""Orchestration service connecting EventRepository with SeatingOptimizer."""

from collections import Counter
from datetime import datetime, timezone
from typing import Optional
import uuid

from app.db.base import EventRepository
from app.models.api import (
    ActivatePlanResponse,
    GuestAssignmentDiffItem,
    LockAssignmentRequest,
    MoveGuestRequest,
    OptimizePlanRequest,
    OptimizePlanResponse,
    PlanComparisonResponse,
    PlanDetailResponse,
    TableOccupancyDelta,
)
from app.models.domain import (
    OptimizerWeights,
    PageResult,
    PlanStatus,
    PlanTrigger,
    RsvpStatus,
    SeatAssignment,
    SeatingPlan,
)
from app.optimizer import OptimizationInput, SeatingOptimizer, SolverConfig
from app.optimizer.diagnostics import validate_solution
from app.optimizer.explain import (
    build_assignment_explanations,
    build_plan_summary,
    compute_soft_metrics,
    recompute_objective_score,
)
from app.services.exceptions import ConflictError, DomainValidationError, NotFoundError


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
        table_ids = {t.table_id for t in workspace.tables}

        previous_map: dict[str, str] = {}
        locked_map: dict[str, str] = {}

        # Load persistent locks from previous_plan_id or currently active plan,
        # and load previous_map for churn minimization when previous_plan_id or LATE_RSVP.
        lock_source_plan_id = request.previous_plan_id or workspace.event.active_plan_id
        apply_churn_from_source = (
            request.previous_plan_id is not None
            or request.trigger == PlanTrigger.LATE_RSVP
        )

        if request.previous_plan_id is not None:
            if self._repo.get_plan(event_id, request.previous_plan_id) is None:
                raise NotFoundError(
                    f"Previous plan '{request.previous_plan_id}' not found for event '{event_id}'"
                )

        if lock_source_plan_id is not None and self._repo.get_plan(event_id, lock_source_plan_id) is not None:
            source_assignments = self._collect_all(
                lambda c: self._repo.list_plan_assignments(
                    event_id, lock_source_plan_id, limit=500, cursor=c
                )
            )
            for item in source_assignments:
                guest = guest_by_id.get(item.guest_id)
                if (
                    guest is not None
                    and guest.rsvp_status == RsvpStatus.CONFIRMED
                    and item.table_id in table_ids
                ):
                    if apply_churn_from_source:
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
            next_version = max((p.version for p in existing_plans), default=0) + 1
            baseline_plan_id = workspace.event.active_plan_id
            baseline_revision: Optional[int] = None
            if baseline_plan_id is not None:
                active_baseline = self._repo.get_plan(event_id, baseline_plan_id)
                if active_baseline is not None:
                    baseline_revision = active_baseline.revision

            plan_obj = SeatingPlan(
                plan_id=plan_id,
                event_id=event_id,
                version=next_version,
                revision=1,
                baseline_plan_id=baseline_plan_id,
                baseline_revision=baseline_revision,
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
            if request.activate:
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

    def activate_plan(self, event_id: str, plan_id: str) -> ActivatePlanResponse:
        """Explicitly activate a validated candidate plan without altering it on failure."""
        workspace = self._repo.get_event_workspace(event_id)
        if workspace is None:
            raise NotFoundError(f"Event '{event_id}' not found")

        plan = self._repo.get_plan(event_id, plan_id)
        if plan is None or plan.event_id != event_id:
            raise NotFoundError(f"Plan '{plan_id}' not found for event '{event_id}'")

        if plan.status not in (PlanStatus.OPTIMAL, PlanStatus.FEASIBLE):
            raise DomainValidationError(
                f"Cannot activate plan '{plan_id}' with status '{plan.status.value}'."
            )

        # Verify recorded baseline active plan ID and revision still match before activation
        current_active_id = workspace.event.active_plan_id
        if current_active_id != plan.plan_id:
            current_active_plan = (
                self._repo.get_plan(event_id, current_active_id)
                if current_active_id is not None
                else None
            )
            current_active_revision = (
                current_active_plan.revision if current_active_plan is not None else None
            )
            if plan.baseline_plan_id != current_active_id:
                if current_active_plan is not None:
                    raise DomainValidationError(
                        f"Plan '{plan_id}' is stale: active plan changed to "
                        f"v{current_active_plan.version} (rev {current_active_revision}) "
                        "after this candidate was generated."
                    )
                raise DomainValidationError(
                    f"Plan '{plan_id}' is stale: baseline active plan "
                    f"'{plan.baseline_plan_id}' is no longer active."
                )
            if (
                current_active_id is not None
                and plan.baseline_revision != current_active_revision
            ):
                active_version = (
                    current_active_plan.version if current_active_plan is not None else "?"
                )
                raise DomainValidationError(
                    f"Plan '{plan_id}' is stale: active plan v{active_version} "
                    f"was modified (revision {plan.baseline_revision} -> "
                    f"{current_active_revision}) after this candidate was generated."
                )

        assignments = self._collect_all(
            lambda c: self._repo.list_plan_assignments(
                event_id, plan_id, limit=500, cursor=c
            )
        )
        locked_map = {a.guest_id: a.table_id for a in assignments if a.is_locked}
        violations = validate_solution(
            event=workspace.event,
            tables=workspace.tables,
            all_guests=workspace.guests,
            conflicts=workspace.conflicts,
            locked_assignments=locked_map,
            assignments=assignments,
        )
        if violations:
            raise DomainValidationError(
                f"Plan '{plan_id}' is stale or violates current event constraints: "
                + "; ".join(v.message for v in violations)
            )

        activated_plan = self._repo.save_plan_and_assignments(
            plan.model_copy(update={"updated_at": datetime.now(timezone.utc)}),
            assignments,
        )
        updated_event = self._repo.update_event(
            workspace.event.model_copy(update={"active_plan_id": activated_plan.plan_id})
        )
        return ActivatePlanResponse(event=updated_event, plan=activated_plan)

    def move_guest(
        self, event_id: str, plan_id: str, request: MoveGuestRequest
    ) -> PlanDetailResponse:
        """Manually move a confirmed guest to another table with full backend validation."""
        workspace = self._repo.get_event_workspace(event_id)
        if workspace is None:
            raise NotFoundError(f"Event '{event_id}' not found")

        plan = self._repo.get_plan(event_id, plan_id)
        if plan is None or plan.event_id != event_id:
            raise NotFoundError(f"Plan '{plan_id}' not found for event '{event_id}'")

        if plan.status not in (PlanStatus.OPTIMAL, PlanStatus.FEASIBLE):
            raise DomainValidationError(
                f"Cannot modify plan '{plan_id}' with status '{plan.status.value}'."
            )

        guest_by_id = {g.guest_id: g for g in workspace.guests}
        table_by_id = {t.table_id: t for t in workspace.tables}

        guest = guest_by_id.get(request.guest_id)
        if guest is None:
            raise NotFoundError(
                f"Guest '{request.guest_id}' not found in event '{event_id}'"
            )
        if guest.rsvp_status != RsvpStatus.CONFIRMED:
            raise DomainValidationError(
                f"Cannot assign guest '{guest.name}' with RSVP status '{guest.rsvp_status.value}'; "
                "only confirmed guests can hold seats."
            )

        target_table = table_by_id.get(request.target_table_id)
        if target_table is None:
            raise NotFoundError(
                f"Table '{request.target_table_id}' not found in event '{event_id}'"
            )

        assignments = self._collect_all(
            lambda c: self._repo.list_plan_assignments(
                event_id, plan_id, limit=500, cursor=c
            )
        )
        by_guest = {a.guest_id: a for a in assignments}
        current = by_guest.get(request.guest_id)
        if current is None:
            raise DomainValidationError(
                f"Guest '{guest.name}' has no assignment in plan '{plan_id}'."
            )

        if current.is_locked:
            src_label = table_by_id.get(current.table_id)
            label_str = src_label.label if src_label else current.table_id
            raise ConflictError(
                f"Guest '{guest.name}' is locked to '{label_str}'. Unlock before moving."
            )

        # Accessibility check
        if guest.needs_wheelchair and not target_table.is_wheelchair_accessible:
            raise DomainValidationError(
                f"Wheelchair-accessible seating required for '{guest.name}', "
                f"but '{target_table.label}' is not wheelchair accessible."
            )

        # Capacity check (excluding moving guest if already at target table)
        occupants_at_target = [
            a.guest_id
            for a in assignments
            if a.table_id == request.target_table_id and a.guest_id != request.guest_id
        ]
        if len(occupants_at_target) + 1 > target_table.capacity:
            raise DomainValidationError(
                f"Table '{target_table.label}' is at full capacity "
                f"({len(occupants_at_target)}/{target_table.capacity})."
            )

        # Symmetric conflict check against all guests seated at target table
        target_set = set(occupants_at_target)
        for conflict in workspace.conflicts:
            other_id: Optional[str] = None
            if conflict.guest_a_id == request.guest_id:
                other_id = conflict.guest_b_id
            elif conflict.guest_b_id == request.guest_id:
                other_id = conflict.guest_a_id
            if other_id and other_id in target_set:
                other_guest = guest_by_id.get(other_id)
                other_name = other_guest.name if other_guest else other_id
                reason_suffix = f" ({conflict.reason})" if conflict.reason else ""
                raise DomainValidationError(
                    f"Conflict violation: '{guest.name}' cannot share table "
                    f"'{target_table.label}' with '{other_name}'{reason_suffix}."
                )

        # Build updated state completely in memory and validate before writing
        guest_to_table = {a.guest_id: a.table_id for a in assignments}
        guest_to_table[request.guest_id] = request.target_table_id

        locked_map = {a.guest_id: a.table_id for a in assignments if a.is_locked}
        if request.lock_after_move is True:
            locked_map[request.guest_id] = request.target_table_id
        elif request.lock_after_move is False:
            locked_map.pop(request.guest_id, None)

        manual_guest_ids = {a.guest_id for a in assignments if a.is_manual}
        manual_guest_ids.add(request.guest_id)

        changed_from_overrides: dict[str, Optional[str]] = {
            a.guest_id: a.changed_from_table_id for a in assignments
        }
        if current.table_id != request.target_table_id:
            changed_from_overrides[request.guest_id] = current.table_id

        confirmed_guests = [
            g for g in workspace.guests if g.rsvp_status == RsvpStatus.CONFIRMED
        ]
        prev_map = {
            a.guest_id: a.changed_from_table_id or a.table_id
            for a in assignments
            if plan.trigger == PlanTrigger.LATE_RSVP
        }

        updated_assignments, churn_count, soft_metrics = build_assignment_explanations(
            plan_id=plan.plan_id,
            event_id=event_id,
            tables=workspace.tables,
            zones=workspace.event.zones,
            confirmed_guests=confirmed_guests,
            guest_to_table=guest_to_table,
            locked_assignments=locked_map,
            previous_assignments=prev_map,
            weights=OptimizerWeights(),
            manual_guest_ids=manual_guest_ids,
            changed_from_overrides=changed_from_overrides,
        )

        violations = validate_solution(
            event=workspace.event,
            tables=workspace.tables,
            all_guests=workspace.guests,
            conflicts=workspace.conflicts,
            locked_assignments=locked_map,
            assignments=updated_assignments,
        )
        if violations:
            raise DomainValidationError(
                "Manual reassignment leaves plan invalid: "
                + "; ".join(v.message for v in violations)
            )

        recomputed_obj = recompute_objective_score(
            tables=workspace.tables,
            zones=workspace.event.zones,
            confirmed_guests=confirmed_guests,
            guest_to_table=guest_to_table,
            previous_assignments=prev_map,
            weights=OptimizerWeights(),
        )
        table_counts = Counter(guest_to_table.values())
        summary = build_plan_summary(
            tables=workspace.tables,
            confirmed_count=len(confirmed_guests),
            assigned_count=len(updated_assignments),
            table_counts=table_counts,
            solver_status=plan.status,
            objective_score=recomputed_obj,
            recomputed_objective_score=recomputed_obj,
            group_cohesion_pct=soft_metrics.group_cohesion_pct,
            group_split_count=soft_metrics.group_split_count,
            elderly_comfort_pct=soft_metrics.elderly_comfort_pct,
            stability_pct=soft_metrics.stability_pct,
            execution_time_ms=plan.metrics.get("execution_time_ms", 0.0),
            optimality_proven=plan.status == PlanStatus.OPTIMAL,
            num_variables=int(plan.metrics.get("num_variables", 0)),
            num_constraints=int(plan.metrics.get("num_constraints", 0)),
            churn_count=churn_count,
        )

        updated_metrics = dict(plan.metrics)
        updated_metrics.update(
            {
                "occupancy_pct": summary.occupancy_pct,
                "tables_used": float(summary.tables_used),
                "group_cohesion_pct": summary.group_cohesion_pct,
                "group_split_count": float(summary.group_split_count),
                "elderly_comfort_pct": summary.elderly_comfort_pct,
                "stability_pct": summary.stability_pct,
                "recomputed_objective_score": recomputed_obj,
            }
        )
        updated_plan = plan.model_copy(
            update={
                "revision": plan.revision + 1,
                "objective_score": recomputed_obj,
                "satisfaction_pct": soft_metrics.weighted_soft_score_pct,
                "churn_count": churn_count,
                "assignment_count": len(updated_assignments),
                "metrics": updated_metrics,
                "updated_at": datetime.now(timezone.utc),
            }
        )
        saved_plan = self._repo.save_plan_and_assignments(
            updated_plan, updated_assignments
        )
        return PlanDetailResponse(
            plan=saved_plan,
            assignments=updated_assignments,
            summary=summary,
        )

    def set_assignment_lock(
        self,
        event_id: str,
        plan_id: str,
        guest_id: str,
        request: LockAssignmentRequest,
    ) -> SeatAssignment:
        """Persistently lock or unlock a guest's seat assignment within a plan."""
        workspace = self._repo.get_event_workspace(event_id)
        if workspace is None:
            raise NotFoundError(f"Event '{event_id}' not found")

        plan = self._repo.get_plan(event_id, plan_id)
        if plan is None or plan.event_id != event_id:
            raise NotFoundError(f"Plan '{plan_id}' not found for event '{event_id}'")

        if plan.status not in (PlanStatus.OPTIMAL, PlanStatus.FEASIBLE):
            raise DomainValidationError(
                f"Cannot modify locks on plan '{plan_id}' with status '{plan.status.value}'."
            )

        guest = next((g for g in workspace.guests if g.guest_id == guest_id), None)
        if guest is None:
            raise NotFoundError(f"Guest '{guest_id}' not found in event '{event_id}'")
        if guest.rsvp_status != RsvpStatus.CONFIRMED:
            raise DomainValidationError(
                f"Cannot lock guest '{guest.name}' with RSVP status '{guest.rsvp_status.value}'."
            )

        assignment = self._repo.get_assignment(event_id, plan_id, guest_id)
        if assignment is None:
            raise NotFoundError(
                f"Guest '{guest_id}' has no seat assignment in plan '{plan_id}'"
            )

        table_by_id = {t.table_id: t for t in workspace.tables}
        table = table_by_id.get(assignment.table_id)
        table_label = table.label if table else assignment.table_id
        lock_reason = f"Pinned to {table_label} by locked seating constraint."

        reasons = [r for r in assignment.reasons if "locked seating constraint" not in r.lower()]
        if request.is_locked:
            reasons.insert(0, lock_reason)
        elif not reasons:
            reasons.append(f"Assigned to {table_label} with balanced table occupancy and zero conflicts.")

        updated = assignment.model_copy(
            update={"is_locked": request.is_locked, "reasons": reasons}
        )
        all_assignments = self._collect_all(
            lambda c: self._repo.list_plan_assignments(
                event_id, plan_id, limit=500, cursor=c
            )
        )
        updated_assignments = [
            updated if a.guest_id == guest_id else a for a in all_assignments
        ]
        self._repo.save_plan_and_assignments(
            plan.model_copy(
                update={
                    "revision": plan.revision + 1,
                    "updated_at": datetime.now(timezone.utc),
                }
            ),
            updated_assignments,
        )
        return updated

    def compare_plans(
        self,
        event_id: str,
        candidate_plan_id: str,
        baseline_plan_id: Optional[str] = None,
    ) -> PlanComparisonResponse:
        """Compare a candidate plan against a baseline plan on the backend."""
        workspace = self._repo.get_event_workspace(event_id)
        if workspace is None:
            raise NotFoundError(f"Event '{event_id}' not found")

        candidate_plan = self._repo.get_plan(event_id, candidate_plan_id)
        if candidate_plan is None or candidate_plan.event_id != event_id:
            raise NotFoundError(
                f"Candidate plan '{candidate_plan_id}' not found for event '{event_id}'"
            )

        resolved_baseline_id = baseline_plan_id
        if resolved_baseline_id is None and workspace.event.active_plan_id != candidate_plan_id:
            resolved_baseline_id = workspace.event.active_plan_id

        baseline_assignments: list[SeatAssignment] = []
        baseline_cohesion: Optional[float] = None
        if resolved_baseline_id is not None:
            baseline_plan = self._repo.get_plan(event_id, resolved_baseline_id)
            if baseline_plan is None or baseline_plan.event_id != event_id:
                raise NotFoundError(
                    f"Baseline plan '{resolved_baseline_id}' not found for event '{event_id}'"
                )
            baseline_assignments = self._collect_all(
                lambda c: self._repo.list_plan_assignments(
                    event_id, resolved_baseline_id, limit=500, cursor=c
                )
            )
            baseline_cohesion = baseline_plan.metrics.get("group_cohesion_pct")

        candidate_assignments = self._collect_all(
            lambda c: self._repo.list_plan_assignments(
                event_id, candidate_plan_id, limit=500, cursor=c
            )
        )

        guest_by_id = {g.guest_id: g for g in workspace.guests}
        table_by_id = {t.table_id: t for t in workspace.tables}
        confirmed_guests = [
            g for g in workspace.guests if g.rsvp_status == RsvpStatus.CONFIRMED
        ]

        base_map = {a.guest_id: a.table_id for a in baseline_assignments}
        cand_map = {a.guest_id: a.table_id for a in candidate_assignments}

        if baseline_cohesion is None and resolved_baseline_id is not None:
            base_confirmed = [g for g in confirmed_guests if g.guest_id in base_map]
            baseline_cohesion = compute_soft_metrics(
                tables=workspace.tables,
                zones=workspace.event.zones,
                confirmed_guests=base_confirmed,
                guest_to_table=base_map,
                previous_assignments={},
                weights=OptimizerWeights(),
            ).group_cohesion_pct

        cand_cohesion = candidate_plan.metrics.get("group_cohesion_pct")
        if cand_cohesion is None:
            cand_cohesion = compute_soft_metrics(
                tables=workspace.tables,
                zones=workspace.event.zones,
                confirmed_guests=confirmed_guests,
                guest_to_table=cand_map,
                previous_assignments={},
                weights=OptimizerWeights(),
            ).group_cohesion_pct

        def _table_label(tid: Optional[str]) -> Optional[str]:
            if tid is None:
                return None
            tbl = table_by_id.get(tid)
            return tbl.label if tbl else tid

        changed_guests: list[GuestAssignmentDiffItem] = []
        newly_assigned_guests: list[GuestAssignmentDiffItem] = []
        removed_or_unconfirmed_guests: list[GuestAssignmentDiffItem] = []
        unchanged_count = 0

        all_assigned_ids = sorted(set(base_map.keys()) | set(cand_map.keys()))
        for gid in all_assigned_ids:
            guest = guest_by_id.get(gid)
            b_tid = base_map.get(gid)
            c_tid = cand_map.get(gid)
            name = guest.name if guest else gid
            group_id = guest.group_id if guest else "Unknown"
            rsvp = guest.rsvp_status if guest else RsvpStatus.DECLINED

            if b_tid is not None and c_tid is not None:
                if b_tid == c_tid:
                    unchanged_count += 1
                else:
                    changed_guests.append(
                        GuestAssignmentDiffItem(
                            guest_id=gid,
                            name=name,
                            group_id=group_id,
                            rsvp_status=rsvp,
                            baseline_table_id=b_tid,
                            baseline_table_label=_table_label(b_tid),
                            candidate_table_id=c_tid,
                            candidate_table_label=_table_label(c_tid),
                        )
                    )
            elif b_tid is None and c_tid is not None:
                newly_assigned_guests.append(
                    GuestAssignmentDiffItem(
                        guest_id=gid,
                        name=name,
                        group_id=group_id,
                        rsvp_status=rsvp,
                        candidate_table_id=c_tid,
                        candidate_table_label=_table_label(c_tid),
                    )
                )
            elif b_tid is not None and c_tid is None:
                if guest is None or guest.rsvp_status != RsvpStatus.CONFIRMED:
                    removed_or_unconfirmed_guests.append(
                        GuestAssignmentDiffItem(
                            guest_id=gid,
                            name=name,
                            group_id=group_id,
                            rsvp_status=rsvp,
                            baseline_table_id=b_tid,
                            baseline_table_label=_table_label(b_tid),
                        )
                    )

        unassigned_confirmed_guests = [
            GuestAssignmentDiffItem(
                guest_id=g.guest_id,
                name=g.name,
                group_id=g.group_id,
                rsvp_status=g.rsvp_status,
                baseline_table_id=base_map.get(g.guest_id),
                baseline_table_label=_table_label(base_map.get(g.guest_id)),
            )
            for g in confirmed_guests
            if g.guest_id not in cand_map
        ]

        base_occ = Counter(base_map.values())
        cand_occ = Counter(cand_map.values())
        table_deltas = [
            TableOccupancyDelta(
                table_id=t.table_id,
                label=t.label,
                capacity=t.capacity,
                baseline_count=base_occ.get(t.table_id, 0),
                candidate_count=cand_occ.get(t.table_id, 0),
                delta=cand_occ.get(t.table_id, 0) - base_occ.get(t.table_id, 0),
            )
            for t in sorted(workspace.tables, key=lambda tbl: (tbl.label, tbl.table_id))
        ]

        cohesion_delta = (
            round(cand_cohesion - baseline_cohesion, 2)
            if baseline_cohesion is not None
            else None
        )

        return PlanComparisonResponse(
            baseline_plan_id=resolved_baseline_id,
            candidate_plan_id=candidate_plan_id,
            changed_count=len(changed_guests),
            unchanged_count=unchanged_count,
            newly_assigned_count=len(newly_assigned_guests),
            removed_or_unconfirmed_count=len(removed_or_unconfirmed_guests),
            unassigned_confirmed_count=len(unassigned_confirmed_guests),
            baseline_group_cohesion_pct=baseline_cohesion,
            candidate_group_cohesion_pct=cand_cohesion,
            group_cohesion_delta_pct=cohesion_delta,
            changed_guests=changed_guests,
            newly_assigned_guests=newly_assigned_guests,
            removed_or_unconfirmed_guests=removed_or_unconfirmed_guests,
            unassigned_confirmed_guests=unassigned_confirmed_guests,
            table_occupancy_deltas=table_deltas,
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
