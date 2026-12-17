"""OR-Tools CP-SAT seating optimization engine.

Mathematical Formulation
------------------------
Let G be the set of guests with rsvp_status == CONFIRMED, and T be the venue tables.
Let K be the set of groups with |G_k| >= 2.

Decision Variables:
  - x[g, t] in {0, 1} : 1 iff confirmed guest g is assigned to table t.
  - y[k, t] in {0, 1} : 1 iff at least one member of group k is assigned to table t.
  - s_b[t], s_g[t] in {0, 1} : 1 iff table t hosts >= 1 bride-side / groom-side guest.
  - mix[t] in {0, 1} : 1 iff table t mixes both bride-side and groom-side guests.
  - d[t] in [0, cap(t)] : linear absolute deviation |occ(t) - target_occ(t)|.
  - c[g] in {0, 1} : churn indicator for guest g with valid previous table t_prev(g).

Hard Constraints (never relaxed):
  1. Assignment:       sum_{t in T} x[g, t] == 1                     for all g in G
  2. Capacity:         sum_{g in G} x[g, t] <= cap(t)                 for all t in T
  3. Accessibility:    x[g, t] == 0                                   for wheelchair g, inaccessible t
  4. Conflicts:        x[a, t] + x[b, t] <= 1                         for conflict (a, b), all t in T
  5. Locked seats:     x[g, t_locked(g)] == 1                         for all locked g

Linking Constraints:
  - Group indicators (explicit bidirectional linear linking):
      x[g, t] <= y[k, t]                for all g in G_k, t in T
      y[k, t] <= sum_{g in G_k} x[g, t] for all k in K, t in T
  - Side cohesion (explicit bidirectional linear linking + equivalence):
      x[g, t] <= s_b[t] (bride), s_b[t] <= sum_{g in G_bride} x[g, t]
      x[g, t] <= s_g[t] (groom), s_g[t] <= sum_{g in G_groom} x[g, t]
      mix[t] <= s_b[t], mix[t] <= s_g[t], s_b[t] + s_g[t] - 1 <= mix[t]
  - Occupancy balance (exact absolute deviation via AddAbsEquality):
      diff[t] == sum_{g} x[g, t] - tau_t
      dev[t] == abs(diff[t])
  - Churn (only for guests with valid previous table t_prev(g)):
      c[g] + x[g, t_prev(g)] == 1

Soft Objective (Minimize):
  w_group * sum_{k} (sum_{t} y[k, t] - 1)
  + w_elderly * sum_{g in G_elderly} sum_{t} p_comfort(t) * x[g, t]
  + w_balance * sum_{t} d[t]
  + w_side * sum_{t} mix[t]
  + w_churn * sum_{g in G_prev} c[g]
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
import time
from typing import Optional
import uuid

from ortools.sat.python import cp_model

from app.models.domain import (
    DiagnosticItem,
    Guest,
    GuestConflict,
    PlanStatus,
    RsvpStatus,
    Side,
    VenueTable,
)
from app.optimizer.diagnostics import run_preflight_diagnostics, validate_solution
from app.optimizer.explain import (
    build_assignment_explanations,
    build_plan_summary,
    recompute_objective_score,
    table_elderly_comfort_penalty,
)
from app.optimizer.types import OptimizationInput, OptimizationOutput, SolverConfig


@dataclass
class _BuiltModel:
    model: cp_model.CpModel
    x: dict[tuple[int, int], cp_model.IntVar]
    confirmed_guests: list[Guest]
    tables: list[VenueTable]
    num_variables: int
    num_constraints: int


class SeatingOptimizer:
    """Stateless, testable OR-Tools CP-SAT wedding seating optimizer."""

    def optimize(
        self,
        problem: OptimizationInput,
        config: Optional[SolverConfig] = None,
        *,
        plan_id: Optional[str] = None,
    ) -> OptimizationOutput:
        """Solve the seating problem and return assignments, summary, and diagnostics."""
        cfg = config or SolverConfig()
        start_ns = time.perf_counter_ns()
        target_plan_id = plan_id or str(uuid.uuid4())

        confirmed_guests = [
            g for g in problem.guests if g.rsvp_status == RsvpStatus.CONFIRMED
        ]
        confirmed_ids = {g.guest_id for g in confirmed_guests}
        active_conflicts = [
            c
            for c in problem.conflicts
            if c.guest_a_id in confirmed_ids and c.guest_b_id in confirmed_ids
        ]

        diagnostics, has_blocking_error = run_preflight_diagnostics(
            event=problem.event,
            tables=problem.tables,
            confirmed_guests=confirmed_guests,
            conflicts=active_conflicts,
            locked_assignments=problem.locked_assignments,
        )

        # Empty confirmed guest list is trivially optimal with 0 assignments
        if not confirmed_guests and not has_blocking_error:
            elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
            summary = build_plan_summary(
                tables=problem.tables,
                confirmed_count=0,
                assigned_count=0,
                table_counts=Counter(),
                solver_status=PlanStatus.OPTIMAL,
                objective_score=0.0,
                recomputed_objective_score=0.0,
                group_cohesion_pct=100.0,
                group_split_count=0,
                elderly_comfort_pct=100.0,
                stability_pct=100.0,
                execution_time_ms=elapsed_ms,
                optimality_proven=True,
                num_variables=0,
                num_constraints=0,
                churn_count=0,
            )
            diagnostics.append(
                DiagnosticItem(
                    code="NO_CONFIRMED_GUESTS",
                    severity="info",
                    message="No confirmed guests to assign; returning empty optimal seating plan.",
                )
            )
            return OptimizationOutput(
                status=PlanStatus.OPTIMAL,
                assignments=[],
                summary=summary,
                diagnostics=diagnostics,
                objective_score=0.0,
                satisfaction_pct=100.0,
            )

        if has_blocking_error:
            elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
            summary = build_plan_summary(
                tables=problem.tables,
                confirmed_count=len(confirmed_guests),
                assigned_count=0,
                table_counts=Counter(),
                solver_status=PlanStatus.INFEASIBLE,
                objective_score=None,
                recomputed_objective_score=None,
                group_cohesion_pct=0.0,
                group_split_count=0,
                elderly_comfort_pct=0.0,
                stability_pct=0.0,
                execution_time_ms=elapsed_ms,
                optimality_proven=False,
                num_variables=0,
                num_constraints=0,
                churn_count=0,
            )
            return OptimizationOutput(
                status=PlanStatus.INFEASIBLE,
                assignments=[],
                summary=summary,
                diagnostics=diagnostics,
                objective_score=None,
                satisfaction_pct=0.0,
            )

        built = self._build_model(
            problem=problem,
            confirmed_guests=confirmed_guests,
            active_conflicts=active_conflicts,
            config=cfg,
        )
        solver = self._configure_solver(cfg)
        raw_status = solver.Solve(built.model)
        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0

        plan_status, optimality_proven = self._map_solver_status(raw_status)

        if plan_status not in (PlanStatus.OPTIMAL, PlanStatus.FEASIBLE):
            if plan_status == PlanStatus.INFEASIBLE:
                diagnostics.append(
                    DiagnosticItem(
                        code="SOLVER_INFEASIBLE",
                        severity="error",
                        message=(
                            "No valid seating assignment satisfies all capacity, "
                            "accessibility, conflict, and locked-seat constraints simultaneously."
                        ),
                    )
                )
            elif plan_status == PlanStatus.UNKNOWN:
                diagnostics.append(
                    DiagnosticItem(
                        code="SOLVER_TIME_LIMIT_NO_SOLUTION",
                        severity="warning",
                        message=(
                            f"Solver did not find a feasible solution within "
                            f"{cfg.time_limit_sec:.2f}s (feasibility undetermined)."
                        ),
                        details={"time_limit_sec": cfg.time_limit_sec},
                    )
                )
            else:
                diagnostics.append(
                    DiagnosticItem(
                        code="SOLVER_MODEL_INVALID",
                        severity="error",
                        message="Internal CP-SAT model validation failed.",
                    )
                )

            summary = build_plan_summary(
                tables=built.tables,
                confirmed_count=len(built.confirmed_guests),
                assigned_count=0,
                table_counts=Counter(),
                solver_status=plan_status,
                objective_score=None,
                recomputed_objective_score=None,
                group_cohesion_pct=0.0,
                group_split_count=0,
                elderly_comfort_pct=0.0,
                stability_pct=0.0,
                execution_time_ms=elapsed_ms,
                optimality_proven=False,
                num_variables=built.num_variables,
                num_constraints=built.num_constraints,
                churn_count=0,
            )
            return OptimizationOutput(
                status=plan_status,
                assignments=[],
                summary=summary,
                diagnostics=diagnostics,
                objective_score=None,
                satisfaction_pct=0.0,
            )

        # Extract solution
        guest_to_table = self._extract_solution(solver, built)
        assignments, churn_count, soft_metrics = build_assignment_explanations(
            plan_id=target_plan_id,
            event_id=problem.event.event_id,
            tables=built.tables,
            zones=problem.event.zones,
            confirmed_guests=built.confirmed_guests,
            guest_to_table=guest_to_table,
            locked_assignments=problem.locked_assignments,
            previous_assignments=problem.previous_assignments,
            weights=cfg.weights,
        )

        # Independent hard-constraint validation against COMPLETE conflict & guest sets
        violations = validate_solution(
            event=problem.event,
            tables=built.tables,
            all_guests=problem.guests,
            conflicts=problem.conflicts,
            locked_assignments=problem.locked_assignments,
            assignments=assignments,
        )
        if violations:
            diagnostics.extend(violations)
            summary = build_plan_summary(
                tables=built.tables,
                confirmed_count=len(built.confirmed_guests),
                assigned_count=0,
                table_counts=Counter(),
                solver_status=PlanStatus.MODEL_INVALID,
                objective_score=None,
                recomputed_objective_score=None,
                group_cohesion_pct=0.0,
                group_split_count=0,
                elderly_comfort_pct=0.0,
                stability_pct=0.0,
                execution_time_ms=elapsed_ms,
                optimality_proven=False,
                num_variables=built.num_variables,
                num_constraints=built.num_constraints,
                churn_count=0,
            )
            return OptimizationOutput(
                status=PlanStatus.MODEL_INVALID,
                assignments=[],
                summary=summary,
                diagnostics=diagnostics,
                objective_score=None,
                satisfaction_pct=0.0,
            )

        table_counts = Counter(guest_to_table.values())
        objective_score = float(solver.ObjectiveValue())
        recomputed_obj = recompute_objective_score(
            tables=built.tables,
            zones=problem.event.zones,
            confirmed_guests=built.confirmed_guests,
            guest_to_table=guest_to_table,
            previous_assignments=problem.previous_assignments,
            weights=cfg.weights,
        )
        if abs(objective_score - recomputed_obj) > 1e-6:
            diagnostics.append(
                DiagnosticItem(
                    code="VALIDATION_OBJECTIVE_MISMATCH",
                    severity="error",
                    message=(
                        f"Solver objective ({objective_score}) does not match "
                        f"independently recomputed objective ({recomputed_obj})."
                    ),
                )
            )
            summary = build_plan_summary(
                tables=built.tables,
                confirmed_count=len(built.confirmed_guests),
                assigned_count=0,
                table_counts=Counter(),
                solver_status=PlanStatus.MODEL_INVALID,
                objective_score=objective_score,
                recomputed_objective_score=recomputed_obj,
                group_cohesion_pct=0.0,
                group_split_count=0,
                elderly_comfort_pct=0.0,
                stability_pct=0.0,
                execution_time_ms=elapsed_ms,
                optimality_proven=False,
                num_variables=built.num_variables,
                num_constraints=built.num_constraints,
                churn_count=0,
            )
            return OptimizationOutput(
                status=PlanStatus.MODEL_INVALID,
                assignments=[],
                summary=summary,
                diagnostics=diagnostics,
                objective_score=None,
                satisfaction_pct=0.0,
            )

        if plan_status == PlanStatus.FEASIBLE:
            diagnostics.append(
                DiagnosticItem(
                    code="SOLVER_FEASIBLE_NOT_PROVEN_OPTIMAL",
                    severity="info",
                    message=(
                        f"Returned best feasible seating plan found within "
                        f"{cfg.time_limit_sec:.2f}s (optimality not proven)."
                    ),
                    details={"time_limit_sec": cfg.time_limit_sec},
                )
            )

        summary = build_plan_summary(
            tables=built.tables,
            confirmed_count=len(built.confirmed_guests),
            assigned_count=len(assignments),
            table_counts=table_counts,
            solver_status=plan_status,
            objective_score=objective_score,
            recomputed_objective_score=recomputed_obj,
            group_cohesion_pct=soft_metrics.group_cohesion_pct,
            group_split_count=soft_metrics.group_split_count,
            elderly_comfort_pct=soft_metrics.elderly_comfort_pct,
            stability_pct=soft_metrics.stability_pct,
            execution_time_ms=elapsed_ms,
            optimality_proven=optimality_proven,
            num_variables=built.num_variables,
            num_constraints=built.num_constraints,
            churn_count=churn_count,
        )

        return OptimizationOutput(
            status=plan_status,
            assignments=assignments,
            summary=summary,
            diagnostics=diagnostics,
            objective_score=objective_score,
            satisfaction_pct=soft_metrics.weighted_soft_score_pct,
        )

    def _build_model(
        self,
        *,
        problem: OptimizationInput,
        confirmed_guests: list[Guest],
        active_conflicts: list[GuestConflict],
        config: SolverConfig,
    ) -> _BuiltModel:
        # Sort canonically for deterministic variable/constraint construction
        guests = sorted(confirmed_guests, key=lambda g: g.guest_id)
        tables = sorted(problem.tables, key=lambda t: t.table_id)
        guest_idx = {g.guest_id: gi for gi, g in enumerate(guests)}
        table_idx = {t.table_id: ti for ti, t in enumerate(tables)}
        zone_map = {z.zone_id: z for z in problem.event.zones}

        model = cp_model.CpModel()
        num_vars = 0
        num_constraints = 0

        # 1. Primary decision variables x[g, t] in {0, 1}
        x: dict[tuple[int, int], cp_model.IntVar] = {}
        for gi in range(len(guests)):
            for ti in range(len(tables)):
                x[(gi, ti)] = model.NewBoolVar(f"x_{gi}_{ti}")
                num_vars += 1

        # 2. Hard Constraint: Exact assignment (each confirmed guest seated at 1 table)
        for gi in range(len(guests)):
            model.AddExactlyOne([x[(gi, ti)] for ti in range(len(tables))])
            num_constraints += 1

        # 3. Hard Constraint: Table capacity
        table_occ_exprs = []
        for ti, table in enumerate(tables):
            occ = sum(x[(gi, ti)] for gi in range(len(guests)))
            table_occ_exprs.append(occ)
            model.Add(occ <= table.capacity)
            num_constraints += 1

        # 4. Hard Constraint: Wheelchair accessibility
        for gi, guest in enumerate(guests):
            if guest.needs_wheelchair:
                for ti, table in enumerate(tables):
                    if not table.is_wheelchair_accessible:
                        model.Add(x[(gi, ti)] == 0)
                        num_constraints += 1

        # 5. Hard Constraint: Explicit do-not-seat-together conflicts
        for conflict in active_conflicts:
            ga_i = guest_idx.get(conflict.guest_a_id)
            gb_i = guest_idx.get(conflict.guest_b_id)
            if ga_i is None or gb_i is None:
                continue
            for ti in range(len(tables)):
                model.Add(x[(ga_i, ti)] + x[(gb_i, ti)] <= 1)
                num_constraints += 1

        # 6. Hard Constraint: Locked assignments
        for guest_id, locked_table_id in problem.locked_assignments.items():
            gi = guest_idx.get(guest_id)
            ti = table_idx.get(locked_table_id)
            if gi is not None and ti is not None:
                model.Add(x[(gi, ti)] == 1)
                num_constraints += 1

        # --- Soft Objective Terms ---
        weights = config.weights
        objective_terms: list[cp_model.LinearExpr] = []

        # A. Group cohesion: y[k, t] linked in BOTH directions to x[g, t]
        groups: dict[str, list[int]] = defaultdict(list)
        for gi, guest in enumerate(guests):
            groups[guest.group_id].append(gi)

        if weights.group_split_weight > 0:
            for k_idx, (_group_id, member_indices) in enumerate(sorted(groups.items())):
                if len(member_indices) < 2:
                    continue
                y_vars: list[cp_model.IntVar] = []
                for ti in range(len(tables)):
                    y_kt = model.NewBoolVar(f"y_{k_idx}_{ti}")
                    num_vars += 1
                    y_vars.append(y_kt)

                    # Explicit bidirectional linear linking:
                    # x[g,t] <= y[k,t] for all g in G_k, and y[k,t] <= sum_{g in G_k} x[g,t]
                    for gi in member_indices:
                        model.Add(x[(gi, ti)] <= y_kt)
                        num_constraints += 1
                    model.Add(y_kt <= sum(x[(gi, ti)] for gi in member_indices))
                    num_constraints += 1

                # Minimize extra tables beyond 1: (sum_t y[k,t] - 1)
                objective_terms.append(weights.group_split_weight * (sum(y_vars) - 1))

        # B. Elderly comfort preference (linear penalty per elderly guest & table)
        if weights.elderly_comfort_weight > 0:
            table_penalties = [
                table_elderly_comfort_penalty(table, zone_map) for table in tables
            ]
            for gi, guest in enumerate(guests):
                if not guest.is_elderly:
                    continue
                for ti, pen in enumerate(table_penalties):
                    if pen > 0:
                        objective_terms.append(
                            (weights.elderly_comfort_weight * pen) * x[(gi, ti)]
                        )

        # C. Exact linear occupancy balance via AddAbsEquality: dev[t] == |occ(t) - target_occ|
        if weights.occupancy_imbalance_weight > 0:
            total_cap = sum(t.capacity for t in tables)
            target_ratio = len(guests) / total_cap if total_cap > 0 else 0.0
            for ti, table in enumerate(tables):
                target_occ = round(target_ratio * table.capacity)
                diff = model.NewIntVar(-target_occ, table.capacity - target_occ, f"diff_{ti}")
                dev = model.NewIntVar(0, table.capacity, f"dev_{ti}")
                num_vars += 2
                model.Add(diff == table_occ_exprs[ti] - target_occ)
                model.AddAbsEquality(dev, diff)
                num_constraints += 2
                objective_terms.append(weights.occupancy_imbalance_weight * dev)

        # D. Side cohesion (exact bidirectional equivalence: mix[t] == 1 iff s_b[t]==1 and s_g[t]==1)
        if weights.side_cohesion_weight > 0:
            bride_indices = [gi for gi, g in enumerate(guests) if g.side == Side.BRIDE]
            groom_indices = [gi for gi, g in enumerate(guests) if g.side == Side.GROOM]
            if bride_indices and groom_indices:
                for ti in range(len(tables)):
                    s_b = model.NewBoolVar(f"sb_{ti}")
                    s_g = model.NewBoolVar(f"sg_{ti}")
                    mix = model.NewBoolVar(f"mix_{ti}")
                    num_vars += 3
                    for gi in bride_indices:
                        model.Add(x[(gi, ti)] <= s_b)
                        num_constraints += 1
                    model.Add(s_b <= sum(x[(gi, ti)] for gi in bride_indices))
                    for gi in groom_indices:
                        model.Add(x[(gi, ti)] <= s_g)
                        num_constraints += 1
                    model.Add(s_g <= sum(x[(gi, ti)] for gi in groom_indices))
                    model.Add(mix <= s_b)
                    model.Add(mix <= s_g)
                    model.Add(s_b + s_g - 1 <= mix)
                    num_constraints += 5
                    objective_terms.append(weights.side_cohesion_weight * mix)

        # E. Re-optimization churn minimization (only guests with valid previous table)
        if weights.churn_weight > 0 and problem.previous_assignments:
            for guest_id, prev_table_id in sorted(problem.previous_assignments.items()):
                gi = guest_idx.get(guest_id)
                prev_ti = table_idx.get(prev_table_id)
                if gi is None or prev_ti is None:
                    continue
                c_g = model.NewBoolVar(f"churn_{gi}")
                num_vars += 1
                model.Add(c_g + x[(gi, prev_ti)] == 1)
                num_constraints += 1
                objective_terms.append(weights.churn_weight * c_g)

        if objective_terms:
            model.Minimize(sum(objective_terms))

        return _BuiltModel(
            model=model,
            x=x,
            confirmed_guests=guests,
            tables=tables,
            num_variables=num_vars,
            num_constraints=num_constraints,
        )

    @staticmethod
    def _configure_solver(config: SolverConfig) -> cp_model.CpSolver:
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = float(config.time_limit_sec)
        solver.parameters.num_search_workers = int(config.num_search_workers)
        if config.random_seed is not None:
            solver.parameters.random_seed = int(config.random_seed)
        return solver

    @staticmethod
    def _map_solver_status(raw_status: int) -> tuple[PlanStatus, bool]:
        if raw_status == cp_model.OPTIMAL:
            return PlanStatus.OPTIMAL, True
        if raw_status == cp_model.FEASIBLE:
            return PlanStatus.FEASIBLE, False
        if raw_status == cp_model.INFEASIBLE:
            return PlanStatus.INFEASIBLE, False
        if raw_status == cp_model.MODEL_INVALID:
            return PlanStatus.MODEL_INVALID, False
        return PlanStatus.UNKNOWN, False

    @staticmethod
    def _extract_solution(
        solver: cp_model.CpSolver, built: _BuiltModel
    ) -> dict[str, str]:
        guest_to_table: dict[str, str] = {}
        for gi, guest in enumerate(built.confirmed_guests):
            for ti, table in enumerate(built.tables):
                if solver.Value(built.x[(gi, ti)]) == 1:
                    guest_to_table[guest.guest_id] = table.table_id
                    break
        return guest_to_table
