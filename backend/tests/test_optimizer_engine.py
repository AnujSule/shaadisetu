"""Comprehensive unit tests for the CP-SAT seating optimization engine."""

from unittest.mock import patch
import uuid

from ortools.sat.python import cp_model

from app.models.domain import (
    Event,
    Guest,
    GuestConflict,
    OptimizerWeights,
    PlanStatus,
    RsvpStatus,
    SeatAssignment,
    Side,
    VenueTable,
    VenueZone,
)
from app.optimizer import OptimizationInput, SeatingOptimizer, SolverConfig
from app.optimizer.diagnostics import validate_solution
from app.optimizer.explain import compute_soft_metrics, recompute_objective_score


def _uid(label: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, label))


def _make_event(name: str = "Test Wedding") -> Event:
    return Event(
        event_id=_uid(f"event:{name}"),
        name=name,
        date="2026-12-20",
        venue_name="Grand Ballroom",
        zones=[
            VenueZone(
                zone_id="z_warm",
                name="Warm Hall",
                is_warm=True,
                near_draught=False,
                is_accessible_route=True,
            ),
            VenueZone(
                zone_id="z_breezy",
                name="Breezy Patio",
                is_warm=False,
                near_draught=True,
                is_accessible_route=False,
            ),
        ],
    )


def _make_table(
    event_id: str,
    label: str,
    capacity: int = 4,
    *,
    accessible: bool = False,
    warm: bool = True,
    draught_free: bool = True,
    zone_id: str | None = "z_warm",
) -> VenueTable:
    return VenueTable(
        table_id=_uid(f"table:{event_id}:{label}"),
        event_id=event_id,
        label=label,
        capacity=capacity,
        zone_id=zone_id,
        is_wheelchair_accessible=accessible,
        is_warm_comfort=warm,
        away_from_draughts=draught_free,
    )


def _make_guest(
    event_id: str,
    name: str,
    *,
    group_id: str = "Family A",
    side: Side = Side.BRIDE,
    rsvp: RsvpStatus = RsvpStatus.CONFIRMED,
    elderly: bool = False,
    wheelchair: bool = False,
) -> Guest:
    return Guest(
        guest_id=_uid(f"guest:{event_id}:{name}"),
        event_id=event_id,
        name=name,
        side=side,
        group_id=group_id,
        rsvp_status=rsvp,
        is_elderly=elderly,
        needs_wheelchair=wheelchair,
    )


def test_basic_assignment_and_rsvp_filtering() -> None:
    event = _make_event("basic")
    t1 = _make_table(event.event_id, "T1", capacity=4, accessible=True)
    t2 = _make_table(event.event_id, "T2", capacity=4)

    g1 = _make_guest(event.event_id, "Confirmed 1", rsvp=RsvpStatus.CONFIRMED)
    g2 = _make_guest(event.event_id, "Confirmed 2", rsvp=RsvpStatus.CONFIRMED)
    g_pending = _make_guest(event.event_id, "Pending", rsvp=RsvpStatus.PENDING)
    g_late = _make_guest(event.event_id, "Late", rsvp=RsvpStatus.LATE_RSVP)
    g_declined = _make_guest(event.event_id, "Declined", rsvp=RsvpStatus.DECLINED)

    res = SeatingOptimizer().optimize(
        OptimizationInput(
            event=event,
            tables=[t1, t2],
            guests=[g1, g2, g_pending, g_late, g_declined],
            conflicts=[],
        )
    )

    assert res.status == PlanStatus.OPTIMAL
    assert res.summary.optimality_proven is True
    assert res.summary.total_confirmed_guests == 2
    assert res.summary.assigned_guests == 2
    assert res.summary.unassigned_guests == 0

    assigned_ids = {a.guest_id for a in res.assignments}
    assert assigned_ids == {g1.guest_id, g2.guest_id}
    assert g_pending.guest_id not in assigned_ids
    assert g_late.guest_id not in assigned_ids
    assert g_declined.guest_id not in assigned_ids


def test_capacity_wheelchair_and_conflicts_enforced() -> None:
    event = _make_event("hard-constraints")
    t_acc = _make_table(event.event_id, "T-Acc", capacity=2, accessible=True)
    t_std = _make_table(event.event_id, "T-Std", capacity=2, accessible=False)
    t_alt = _make_table(event.event_id, "T-Alt", capacity=2, accessible=False)

    g_wc1 = _make_guest(event.event_id, "WC 1", group_id="G1", wheelchair=True)
    g_wc2 = _make_guest(event.event_id, "WC 2", group_id="G2", wheelchair=True)
    g_a = _make_guest(event.event_id, "Rival A", group_id="G1")
    g_b = _make_guest(event.event_id, "Rival B", group_id="G1")

    conflict = GuestConflict(
        conflict_id=_uid("c1"),
        event_id=event.event_id,
        guest_a_id=g_a.guest_id,
        guest_b_id=g_b.guest_id,
        reason="Rivalry",
    )

    res = SeatingOptimizer().optimize(
        OptimizationInput(
            event=event,
            tables=[t_acc, t_std, t_alt],
            guests=[g_wc1, g_wc2, g_a, g_b],
            conflicts=[conflict],
        )
    )

    assert res.status == PlanStatus.OPTIMAL
    assign_map = {a.guest_id: a.table_id for a in res.assignments}
    assert assign_map[g_wc1.guest_id] == t_acc.table_id
    assert assign_map[g_wc2.guest_id] == t_acc.table_id
    assert assign_map[g_a.guest_id] != assign_map[g_b.guest_id]
    # Capacity 2 per table strictly respected
    assert sum(1 for tid in assign_map.values() if tid == t_acc.table_id) == 2
    assert sum(1 for tid in assign_map.values() if tid == t_std.table_id) <= 2
    assert sum(1 for tid in assign_map.values() if tid == t_alt.table_id) <= 2


def test_locked_assignments_preserved() -> None:
    event = _make_event("locks")
    t1 = _make_table(event.event_id, "T1", capacity=3, accessible=True)
    t2 = _make_table(event.event_id, "T2", capacity=3, accessible=True)

    g1 = _make_guest(event.event_id, "G1", group_id="Sharma")
    g2 = _make_guest(event.event_id, "G2", group_id="Sharma")
    g3 = _make_guest(event.event_id, "G3", group_id="Sharma")

    res = SeatingOptimizer().optimize(
        OptimizationInput(
            event=event,
            tables=[t1, t2],
            guests=[g1, g2, g3],
            conflicts=[],
            locked_assignments={g1.guest_id: t2.table_id},
        )
    )

    assert res.status == PlanStatus.OPTIMAL
    assign_map = {a.guest_id: a for a in res.assignments}
    assert assign_map[g1.guest_id].table_id == t2.table_id
    assert assign_map[g1.guest_id].is_locked is True
    assert any("locked" in r.lower() for r in assign_map[g1.guest_id].reasons)


def test_group_cohesion_and_elderly_comfort_soft_objectives() -> None:
    event = _make_event("soft")
    t_warm = _make_table(
        event.event_id, "Warm-1", capacity=4, warm=True, draught_free=True, zone_id="z_warm"
    )
    t_cold = _make_table(
        event.event_id, "Cold-2", capacity=4, warm=False, draught_free=False, zone_id="z_breezy"
    )

    elderly_guests = [
        _make_guest(event.event_id, f"Elder {i}", group_id="Elders", elderly=True)
        for i in range(4)
    ]

    res = SeatingOptimizer().optimize(
        OptimizationInput(
            event=event,
            tables=[t_warm, t_cold],
            guests=elderly_guests,
            conflicts=[],
        ),
        SolverConfig(
            weights=OptimizerWeights(
                group_split_weight=100,
                elderly_comfort_weight=50,
                occupancy_imbalance_weight=0,
                side_cohesion_weight=0,
            )
        ),
    )

    assert res.status == PlanStatus.OPTIMAL
    # All 4 elderly family members should sit together at Warm-1, not Cold-2 or split
    assert {a.table_id for a in res.assignments} == {t_warm.table_id}
    assert all(
        any("warm, draught-free" in r.lower() for r in a.reasons)
        for a in res.assignments
    )


def test_reoptimization_minimizes_churn_and_ignores_new_guests() -> None:
    event = _make_event("churn")
    t1 = _make_table(event.event_id, "T1", capacity=3)
    t2 = _make_table(event.event_id, "T2", capacity=3)

    g1 = _make_guest(event.event_id, "Existing 1", group_id="G1")
    g2 = _make_guest(event.event_id, "Existing 2", group_id="G1")
    g_new = _make_guest(event.event_id, "Newly Confirmed", group_id="G2")

    res = SeatingOptimizer().optimize(
        OptimizationInput(
            event=event,
            tables=[t1, t2],
            guests=[g1, g2, g_new],
            conflicts=[],
            previous_assignments={
                g1.guest_id: t1.table_id,
                g2.guest_id: t1.table_id,
            },
        ),
        SolverConfig(trigger="late_rsvp"),
    )

    assert res.status == PlanStatus.OPTIMAL
    assign_map = {a.guest_id: a for a in res.assignments}
    assert assign_map[g1.guest_id].table_id == t1.table_id
    assert assign_map[g2.guest_id].table_id == t1.table_id
    assert assign_map[g_new.guest_id].table_id == t2.table_id
    assert res.summary.churn_count == 0
    assert assign_map[g_new.guest_id].changed_from_table_id is None
    assert any("kept at previous table" in r.lower() for r in assign_map[g1.guest_id].reasons)


def test_infeasible_capacity_and_wheelchair_diagnostics() -> None:
    event = _make_event("infeasible")
    t_small = _make_table(event.event_id, "T1", capacity=2, accessible=False)
    guests = [
        _make_guest(event.event_id, "G1", wheelchair=True),
        _make_guest(event.event_id, "G2"),
        _make_guest(event.event_id, "G3"),
    ]

    res = SeatingOptimizer().optimize(
        OptimizationInput(
            event=event,
            tables=[t_small],
            guests=guests,
            conflicts=[],
        )
    )

    assert res.status == PlanStatus.INFEASIBLE
    assert res.assignments == []
    codes = {d.code for d in res.diagnostics}
    assert "INSUFFICIENT_TOTAL_CAPACITY" in codes
    assert "INSUFFICIENT_WHEELCHAIR_CAPACITY" in codes


def test_conflicting_locked_assignments_returns_infeasible() -> None:
    event = _make_event("lock-conflict")
    t1 = _make_table(event.event_id, "T1", capacity=4)
    g1 = _make_guest(event.event_id, "G1")
    g2 = _make_guest(event.event_id, "G2")
    conflict = GuestConflict(
        conflict_id=_uid("c-lock"),
        event_id=event.event_id,
        guest_a_id=g1.guest_id,
        guest_b_id=g2.guest_id,
    )

    res = SeatingOptimizer().optimize(
        OptimizationInput(
            event=event,
            tables=[t1],
            guests=[g1, g2],
            conflicts=[conflict],
            locked_assignments={
                g1.guest_id: t1.table_id,
                g2.guest_id: t1.table_id,
            },
        )
    )

    assert res.status == PlanStatus.INFEASIBLE
    assert res.assignments == []
    assert any(d.code == "CONFLICTING_LOCKED_ASSIGNMENTS" for d in res.diagnostics)


def test_unknown_and_feasible_non_optimal_outcomes_handled_distinctly() -> None:
    event = _make_event("statuses")
    t1 = _make_table(event.event_id, "T1", capacity=3)
    t2 = _make_table(event.event_id, "T2", capacity=3)
    g1 = _make_guest(event.event_id, "G1")
    g2 = _make_guest(event.event_id, "G2")

    # Simulate UNKNOWN (timeout without feasible solution) -> must NOT be INFEASIBLE
    with patch.object(cp_model.CpSolver, "Solve", return_value=cp_model.UNKNOWN):
        unknown_res = SeatingOptimizer().optimize(
            OptimizationInput(event=event, tables=[t1, t2], guests=[g1, g2], conflicts=[]),
            SolverConfig(time_limit_sec=0.01),
        )
    assert unknown_res.status == PlanStatus.UNKNOWN
    assert unknown_res.status != PlanStatus.INFEASIBLE
    assert unknown_res.assignments == []
    assert any(d.code == "SOLVER_TIME_LIMIT_NO_SOLUTION" for d in unknown_res.diagnostics)

    # Simulate FEASIBLE (solution found before proving optimality)
    with patch.object(cp_model.CpSolver, "Solve", return_value=cp_model.FEASIBLE), patch.object(
        cp_model.CpSolver, "ObjectiveValue", return_value=20.0
    ), patch.object(
        cp_model.CpSolver,
        "Value",
        side_effect=lambda var: 1 if str(var).endswith("_0") else 0,
    ):
        feasible_res = SeatingOptimizer().optimize(
            OptimizationInput(event=event, tables=[t1, t2], guests=[g1, g2], conflicts=[]),
            SolverConfig(time_limit_sec=0.5),
        )
    assert feasible_res.status == PlanStatus.FEASIBLE
    assert feasible_res.summary.optimality_proven is False
    assert feasible_res.summary.recomputed_objective_score == 20.0
    assert len(feasible_res.assignments) == 2
    assert (
        validate_solution(
            event=event,
            tables=[t1, t2],
            all_guests=[g1, g2],
            conflicts=[],
            locked_assignments={},
            assignments=feasible_res.assignments,
        )
        == []
    )


def test_empty_confirmed_guest_list_returns_optimal_empty_plan() -> None:
    event = _make_event("empty")
    t1 = _make_table(event.event_id, "T1", capacity=6)
    g_declined = _make_guest(event.event_id, "Declined", rsvp=RsvpStatus.DECLINED)

    res = SeatingOptimizer().optimize(
        OptimizationInput(event=event, tables=[t1], guests=[g_declined], conflicts=[])
    )
    assert res.status == PlanStatus.OPTIMAL
    assert res.assignments == []
    assert res.summary.total_confirmed_guests == 0
    assert res.summary.assigned_guests == 0
    assert any(d.code == "NO_CONFIRMED_GUESTS" for d in res.diagnostics)


def test_deterministic_results_with_fixed_seed_and_single_worker() -> None:
    event = _make_event("deterministic")
    tables = [_make_table(event.event_id, f"T{i}", capacity=4) for i in range(4)]
    guests = [
        _make_guest(event.event_id, f"Guest {i}", group_id=f"Grp {i // 3}")
        for i in range(10)
    ]

    cfg = SolverConfig(time_limit_sec=5.0, random_seed=123, num_search_workers=1)
    r1 = SeatingOptimizer().optimize(
        OptimizationInput(event=event, tables=tables, guests=guests, conflicts=[]), cfg
    )
    r2 = SeatingOptimizer().optimize(
        OptimizationInput(event=event, tables=tables, guests=guests, conflicts=[]), cfg
    )

    assert r1.status == PlanStatus.OPTIMAL
    assert [(a.guest_id, a.table_id) for a in r1.assignments] == [
        (a.guest_id, a.table_id) for a in r2.assignments
    ]


def test_explanations_accurately_reflect_split_group_and_non_warm_elderly() -> None:
    event = _make_event("honest-explain")
    t_cold1 = _make_table(
        event.event_id, "Patio-1", capacity=2, warm=False, draught_free=False, zone_id="z_breezy"
    )
    t_cold2 = _make_table(
        event.event_id, "Patio-2", capacity=2, warm=False, draught_free=False, zone_id="z_breezy"
    )
    guests = [
        _make_guest(event.event_id, f"Elder {i}", group_id="BigFamily", elderly=True)
        for i in range(4)
    ]

    res = SeatingOptimizer().optimize(
        OptimizationInput(event=event, tables=[t_cold1, t_cold2], guests=guests, conflicts=[])
    )
    assert res.status == PlanStatus.OPTIMAL
    for assignment in res.assignments:
        assert not any("warm, draught-free" in r.lower() for r in assignment.reasons)
        assert any("warm/draught-free" in p.lower() for p in assignment.soft_penalties)
        assert any("spans 2 tables" in p.lower() for p in assignment.soft_penalties)


def test_group_cohesion_metric_handles_split_groups_and_singletons() -> None:
    event = _make_event("cohesion-metric")
    t1 = _make_table(event.event_id, "T1", capacity=4)
    t2 = _make_table(event.event_id, "T2", capacity=4)
    t3 = _make_table(event.event_id, "T3", capacity=2)

    # 8-member family split 4 + 4 => (4 - 1) / (8 - 1) = 3/7 = 42.86%
    # 1 singleton guest => excluded from multi-group cohesion average
    family = [_make_guest(event.event_id, f"Fam {i}", group_id="BigFam") for i in range(8)]
    singleton = _make_guest(event.event_id, "Solo", group_id="SoloGrp")
    guest_to_table = {g.guest_id: t1.table_id for g in family[:4]}
    guest_to_table.update({g.guest_id: t2.table_id for g in family[4:]})
    guest_to_table[singleton.guest_id] = t3.table_id

    metrics = compute_soft_metrics(
        tables=[t1, t2, t3],
        zones=event.zones,
        confirmed_guests=[*family, singleton],
        guest_to_table=guest_to_table,
        previous_assignments={},
        weights=OptimizerWeights(),
    )
    assert metrics.group_cohesion_pct == 42.86
    assert metrics.group_split_count == 1


def test_model_invalid_status_mapping_and_locked_exceeding_capacity() -> None:
    event = _make_event("invalid-and-cap")
    t1 = _make_table(event.event_id, "T1", capacity=1)
    g1 = _make_guest(event.event_id, "G1")
    g2 = _make_guest(event.event_id, "G2")

    # Locked assignments exceeding capacity
    cap_res = SeatingOptimizer().optimize(
        OptimizationInput(
            event=event,
            tables=[t1],
            guests=[g1, g2],
            conflicts=[],
            locked_assignments={g1.guest_id: t1.table_id, g2.guest_id: t1.table_id},
        )
    )
    assert cap_res.status == PlanStatus.INFEASIBLE
    assert any(d.code == "LOCKED_CAPACITY_EXCEEDED" for d in cap_res.diagnostics)

    # MODEL_INVALID status mapping
    t2 = _make_table(event.event_id, "T2", capacity=2)
    with patch.object(cp_model.CpSolver, "Solve", return_value=cp_model.MODEL_INVALID):
        inv_res = SeatingOptimizer().optimize(
            OptimizationInput(event=event, tables=[t1, t2], guests=[g1, g2], conflicts=[])
        )
    assert inv_res.status == PlanStatus.MODEL_INVALID
    assert any(d.code == "SOLVER_MODEL_INVALID" for d in inv_res.diagnostics)


def test_newly_confirmed_guest_forces_move_with_accurate_churn_and_explanations() -> None:
    event = _make_event("forced-move")
    t_acc = _make_table(event.event_id, "T-Acc", capacity=1, accessible=True)
    t_std = _make_table(event.event_id, "T-Std", capacity=2, accessible=False)

    g_existing = _make_guest(event.event_id, "Existing", group_id="G1", wheelchair=False)
    g_new_wc = _make_guest(event.event_id, "Late Wheelchair", group_id="G2", wheelchair=True)

    res = SeatingOptimizer().optimize(
        OptimizationInput(
            event=event,
            tables=[t_acc, t_std],
            guests=[g_existing, g_new_wc],
            conflicts=[],
            previous_assignments={g_existing.guest_id: t_acc.table_id},
        ),
        SolverConfig(trigger="late_rsvp"),
    )
    assert res.status == PlanStatus.OPTIMAL
    by_guest = {a.guest_id: a for a in res.assignments}
    assert by_guest[g_new_wc.guest_id].table_id == t_acc.table_id
    assert by_guest[g_existing.guest_id].table_id == t_std.table_id
    assert by_guest[g_existing.guest_id].changed_from_table_id == t_acc.table_id
    assert any("Moved from T-Acc to T-Std" in p for p in by_guest[g_existing.guest_id].soft_penalties)
    assert res.summary.churn_count == 1


def test_independent_validator_checks_event_ownership_seat_index_and_all_conflicts() -> None:
    event = _make_event("validator-strict")
    other_event_id = _uid("foreign-event")
    t1 = _make_table(event.event_id, "T1", capacity=2)
    t_foreign = _make_table(other_event_id, "T-Foreign", capacity=2)
    g1 = _make_guest(event.event_id, "G1")
    g_foreign_declined = Guest(
        guest_id=_uid("foreign-guest"),
        event_id=other_event_id,
        name="Foreign Declined",
        group_id="F",
        rsvp_status=RsvpStatus.DECLINED,
    )

    bad_assignments = [
        SeatAssignment(
            plan_id=_uid("p-val"),
            event_id=event.event_id,
            guest_id=g1.guest_id,
            table_id=t1.table_id,
            seat_index=5,  # Out of bounds for capacity=2
        ),
        SeatAssignment(
            plan_id=_uid("p-val"),
            event_id=other_event_id,  # Cross-event assignment
            guest_id=g1.guest_id,
            table_id=t1.table_id,
            seat_index=0,
        ),
    ]
    violations = validate_solution(
        event=event,
        tables=[t1, t_foreign],
        all_guests=[g1, g_foreign_declined],
        conflicts=[],
        locked_assignments={},
        assignments=bad_assignments,
    )
    codes = {v.code for v in violations}
    assert "VALIDATION_CROSS_EVENT_GUEST" in codes
    assert "VALIDATION_CROSS_EVENT_TABLE" in codes
    assert "VALIDATION_CROSS_EVENT_ASSIGNMENT" in codes
    assert "VALIDATION_SEAT_INDEX_OUT_OF_BOUNDS" in codes

    # Duplicate seat_index check
    g2 = _make_guest(event.event_id, "G2")
    dup_slot = [
        SeatAssignment(
            plan_id=_uid("p-dup"),
            event_id=event.event_id,
            guest_id=g1.guest_id,
            table_id=t1.table_id,
            seat_index=0,
        ),
        SeatAssignment(
            plan_id=_uid("p-dup"),
            event_id=event.event_id,
            guest_id=g2.guest_id,
            table_id=t1.table_id,
            seat_index=0,
        ),
    ]
    dup_codes = {
        v.code
        for v in validate_solution(
            event=event,
            tables=[t1],
            all_guests=[g1, g2],
            conflicts=[],
            locked_assignments={},
            assignments=dup_slot,
        )
    }
    assert "VALIDATION_DUPLICATE_SEAT_INDEX" in dup_codes


def test_objective_recomputation_matches_solver_on_mixed_sides_and_imbalance() -> None:
    event = _make_event("obj-exact")
    t1 = _make_table(event.event_id, "T1", capacity=5)
    t2 = _make_table(event.event_id, "T2", capacity=5)
    guests = [
        _make_guest(event.event_id, "B1", group_id="G1", side=Side.BRIDE),
        _make_guest(event.event_id, "B2", group_id="G1", side=Side.BRIDE),
        _make_guest(event.event_id, "G1", group_id="G2", side=Side.GROOM, elderly=True),
        _make_guest(event.event_id, "G2", group_id="G2", side=Side.GROOM),
        _make_guest(event.event_id, "M1", group_id="G3", side=Side.MUTUAL),
    ]

    weights = OptimizerWeights(
        group_split_weight=100,
        elderly_comfort_weight=35,
        occupancy_imbalance_weight=10,
        side_cohesion_weight=5,
        churn_weight=80,
    )
    res = SeatingOptimizer().optimize(
        OptimizationInput(
            event=event,
            tables=[t1, t2],
            guests=guests,
            conflicts=[],
            previous_assignments={guests[0].guest_id: t2.table_id},
        ),
        SolverConfig(weights=weights, num_search_workers=1),
    )
    assert res.status == PlanStatus.OPTIMAL
    recomputed = recompute_objective_score(
        tables=[t1, t2],
        zones=event.zones,
        confirmed_guests=guests,
        guest_to_table={a.guest_id: a.table_id for a in res.assignments},
        previous_assignments={guests[0].guest_id: t2.table_id},
        weights=weights,
    )
    assert res.objective_score == recomputed
    assert res.summary.recomputed_objective_score == recomputed
