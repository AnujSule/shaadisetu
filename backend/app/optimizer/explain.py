"""Deterministic, condition-derived explainability, normalized metrics, and objective recomputation."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Optional

from app.models.domain import (
    Guest,
    OptimizerWeights,
    PlanStatus,
    SeatAssignment,
    SeatingPlanSummary,
    Side,
    TableOccupancy,
    VenueTable,
    VenueZone,
)


def table_elderly_comfort_penalty(
    table: VenueTable,
    zone_map: dict[str, VenueZone],
) -> int:
    """Return comfort penalty in {0, 1, 2} for seating an elderly guest at ``table``."""
    is_warm = table.is_warm_comfort
    draught_free = table.away_from_draughts
    if table.zone_id and table.zone_id in zone_map:
        zone = zone_map[table.zone_id]
        is_warm = is_warm and zone.is_warm
        draught_free = draught_free and (not zone.near_draught)

    penalty = 0
    if not is_warm:
        penalty += 1
    if not draught_free:
        penalty += 1
    return penalty


@dataclass(frozen=True)
class SoftMetricsBreakdown:
    """Independently normalized soft-constraint quality metrics."""

    group_cohesion_pct: float
    group_split_count: int
    elderly_comfort_pct: float
    stability_pct: float
    weighted_soft_score_pct: float


def compute_soft_metrics(
    *,
    tables: list[VenueTable],
    zones: list[VenueZone],
    confirmed_guests: list[Guest],
    guest_to_table: dict[str, str],
    previous_assignments: dict[str, str],
    weights: OptimizerWeights,
) -> SoftMetricsBreakdown:
    """Compute normalized, transparent soft-objective metrics.

    Methodology:
    - Group cohesion (``group_cohesion_pct``):
      Over all multi-member confirmed groups K = {k : n_k >= 2}, let m_k be the
      largest subgroup of group k seated together at any single table. Each group
      scores c_k = (m_k - 1) / (n_k - 1) in [0, 1]. Singleton groups (n_k = 1)
      cannot split and are excluded. ``group_cohesion_pct`` is mean(c_k) * 100
      (100.0 if K is empty). Note: if n_k > max(table capacity), 100% is
      physically unreachable, and c_k depends only on m_k; ``group_split_count``
      separately counts sum_{k in K} (tables_occupied(k) - 1).
    - Elderly comfort (``elderly_comfort_pct``):
      100 * (1 - sum_penalties / (2 * |G_elderly|)) across confirmed elderly guests
      (100.0 if |G_elderly| == 0).
    - Stability (``stability_pct``):
      Percentage of confirmed guests with a valid previous table who stayed at
      that table (100.0 if no valid previous assignments).
    - Aggregate weighted soft score (``weighted_soft_score_pct``):
      Weighted mean of the applicable dimensions above using the active
      configured weights (group_split_weight, elderly_comfort_weight, churn_weight).
    """
    table_by_id = {t.table_id: t for t in tables}
    zone_by_id = {z.zone_id: z for z in zones}

    group_members: dict[str, list[Guest]] = defaultdict(list)
    group_tables: dict[str, Counter[str]] = defaultdict(Counter)
    for guest in confirmed_guests:
        group_members[guest.group_id].append(guest)
        tid = guest_to_table.get(guest.guest_id)
        if tid is not None:
            group_tables[guest.group_id][tid] += 1

    # 1. Group cohesion over groups with n_k >= 2
    group_scores: list[float] = []
    group_split_count = 0
    for gid, members in group_members.items():
        n_k = len(members)
        if n_k < 2:
            continue
        counts = group_tables[gid]
        m_k = max(counts.values()) if counts else 1
        group_scores.append((m_k - 1) / (n_k - 1))
        if len(counts) > 1:
            group_split_count += len(counts) - 1

    group_cohesion_pct = (
        round((sum(group_scores) / len(group_scores)) * 100.0, 2)
        if group_scores
        else 100.0
    )

    # 2. Elderly comfort
    elderly_guests = [g for g in confirmed_guests if g.is_elderly]
    if elderly_guests:
        total_elderly_pen = sum(
            table_elderly_comfort_penalty(table_by_id[guest_to_table[g.guest_id]], zone_by_id)
            for g in elderly_guests
            if g.guest_id in guest_to_table and guest_to_table[g.guest_id] in table_by_id
        )
        elderly_comfort_pct = round(
            (1.0 - (total_elderly_pen / (2.0 * len(elderly_guests)))) * 100.0, 2
        )
    else:
        elderly_comfort_pct = 100.0

    # 3. Re-optimization stability
    valid_prev_guests = [
        g
        for g in confirmed_guests
        if g.guest_id in previous_assignments
        and previous_assignments[g.guest_id] in table_by_id
    ]
    if valid_prev_guests:
        kept = sum(
            1
            for g in valid_prev_guests
            if guest_to_table.get(g.guest_id) == previous_assignments[g.guest_id]
        )
        stability_pct = round((kept / len(valid_prev_guests)) * 100.0, 2)
    else:
        stability_pct = 100.0

    # 4. Normalized weighted aggregate across applicable active dimensions
    weighted_sum = 0.0
    total_weight = 0.0
    if group_scores and weights.group_split_weight > 0:
        weighted_sum += weights.group_split_weight * group_cohesion_pct
        total_weight += weights.group_split_weight
    if elderly_guests and weights.elderly_comfort_weight > 0:
        weighted_sum += weights.elderly_comfort_weight * elderly_comfort_pct
        total_weight += weights.elderly_comfort_weight
    if valid_prev_guests and weights.churn_weight > 0:
        weighted_sum += weights.churn_weight * stability_pct
        total_weight += weights.churn_weight

    weighted_soft_score_pct = (
        round(weighted_sum / total_weight, 2) if total_weight > 0 else 100.0
    )

    return SoftMetricsBreakdown(
        group_cohesion_pct=group_cohesion_pct,
        group_split_count=group_split_count,
        elderly_comfort_pct=elderly_comfort_pct,
        stability_pct=stability_pct,
        weighted_soft_score_pct=weighted_soft_score_pct,
    )


def recompute_objective_score(
    *,
    tables: list[VenueTable],
    zones: list[VenueZone],
    confirmed_guests: list[Guest],
    guest_to_table: dict[str, str],
    previous_assignments: dict[str, str],
    weights: OptimizerWeights,
) -> float:
    """Independently recompute the exact CP-SAT objective from a returned assignment."""
    table_by_id = {t.table_id: t for t in tables}
    zone_by_id = {z.zone_id: z for z in zones}

    # 1. Group split term
    group_tables: dict[str, set[str]] = defaultdict(set)
    group_sizes: Counter[str] = Counter()
    for g in confirmed_guests:
        group_sizes[g.group_id] += 1
        tid = guest_to_table.get(g.guest_id)
        if tid is not None:
            group_tables[g.group_id].add(tid)

    group_splits = sum(
        len(group_tables[gid]) - 1
        for gid, sz in group_sizes.items()
        if sz >= 2 and group_tables[gid]
    )
    obj = weights.group_split_weight * group_splits

    # 2. Elderly comfort term
    if weights.elderly_comfort_weight > 0:
        elderly_pen = sum(
            table_elderly_comfort_penalty(table_by_id[guest_to_table[g.guest_id]], zone_by_id)
            for g in confirmed_guests
            if g.is_elderly and g.guest_id in guest_to_table
        )
        obj += weights.elderly_comfort_weight * elderly_pen

    # 3. Linear occupancy balance term
    if weights.occupancy_imbalance_weight > 0 and tables:
        total_cap = sum(t.capacity for t in tables)
        target_ratio = len(confirmed_guests) / total_cap if total_cap > 0 else 0.0
        occ = Counter(guest_to_table.values())
        dev_sum = sum(
            abs(occ.get(t.table_id, 0) - round(target_ratio * t.capacity))
            for t in tables
        )
        obj += weights.occupancy_imbalance_weight * dev_sum

    # 4. Side cohesion term
    if weights.side_cohesion_weight > 0:
        has_bride = any(g.side == Side.BRIDE for g in confirmed_guests)
        has_groom = any(g.side == Side.GROOM for g in confirmed_guests)
        if has_bride and has_groom:
            sides_per_table: dict[str, set[Side]] = defaultdict(set)
            for g in confirmed_guests:
                tid = guest_to_table.get(g.guest_id)
                if tid is not None:
                    sides_per_table[tid].add(g.side)
            mixed_tables = sum(
                1
                for sides in sides_per_table.values()
                if Side.BRIDE in sides and Side.GROOM in sides
            )
            obj += weights.side_cohesion_weight * mixed_tables

    # 5. Churn term
    if weights.churn_weight > 0 and previous_assignments:
        churn = sum(
            1
            for g in confirmed_guests
            if g.guest_id in previous_assignments
            and previous_assignments[g.guest_id] in table_by_id
            and guest_to_table.get(g.guest_id) != previous_assignments[g.guest_id]
        )
        obj += weights.churn_weight * churn

    return float(obj)


def _resolve_seat_indices(
    *,
    ordered_guests: list[Guest],
    guest_to_table: dict[str, str],
    table_by_id: dict[str, VenueTable],
    seat_index_overrides: dict[str, int],
) -> dict[str, int]:
    """Map every seated guest to a unique, in-bounds chair index at their table.

    Honoured overrides win the chair they ask for. An override that is out of
    bounds for the table or collides with an already-pinned chair is dropped
    rather than raising, so a stale client payload degrades to automatic packing
    instead of failing the whole edit.
    """
    taken: dict[str, set[int]] = defaultdict(set)
    resolved: dict[str, int] = {}

    for guest in ordered_guests:
        requested = seat_index_overrides.get(guest.guest_id)
        if requested is None:
            continue
        tid = guest_to_table[guest.guest_id]
        table = table_by_id.get(tid)
        if table is None or requested < 0 or requested >= table.capacity:
            continue
        if requested in taken[tid]:
            continue
        taken[tid].add(requested)
        resolved[guest.guest_id] = requested

    next_free: dict[str, int] = defaultdict(int)
    for guest in ordered_guests:
        if guest.guest_id in resolved:
            continue
        tid = guest_to_table[guest.guest_id]
        seat = next_free[tid]
        while seat in taken[tid]:
            seat += 1
        taken[tid].add(seat)
        next_free[tid] = seat + 1
        resolved[guest.guest_id] = seat

    return resolved


def build_assignment_explanations(
    *,
    plan_id: str,
    event_id: str,
    tables: list[VenueTable],
    zones: list[VenueZone],
    confirmed_guests: list[Guest],
    guest_to_table: dict[str, str],
    locked_assignments: dict[str, str],
    previous_assignments: dict[str, str],
    weights: Optional[OptimizerWeights] = None,
    manual_guest_ids: Optional[set[str]] = None,
    changed_from_overrides: Optional[dict[str, Optional[str]]] = None,
    seat_index_overrides: Optional[dict[str, int]] = None,
) -> tuple[list[SeatAssignment], int, SoftMetricsBreakdown]:
    """Build per-guest SeatAssignment records with verified reasons and penalties.

    Confirmed guests missing from ``guest_to_table`` are simply left unseated, so
    the interactive canvas can hold a partially assigned plan while an organizer
    rearranges guests.

    ``seat_index_overrides`` pins specific guests to specific chairs (chair-level
    drag and drop). Pinned chairs are reserved first; every remaining guest is then
    packed into the lowest free chair at their table in deterministic name order, so
    a plan built without overrides is byte-identical to the pre-Phase-4 behaviour.

    Returns ``(assignments, churn_count, soft_metrics)``.
    """
    table_by_id = {t.table_id: t for t in tables}
    zone_by_id = {z.zone_id: z for z in zones}

    group_members: dict[str, list[Guest]] = defaultdict(list)
    group_tables: dict[str, Counter[str]] = defaultdict(Counter)
    for guest in confirmed_guests:
        group_members[guest.group_id].append(guest)
        assigned_tid = guest_to_table.get(guest.guest_id)
        if assigned_tid is not None:
            group_tables[guest.group_id][assigned_tid] += 1

    ordered_guests = sorted(
        (g for g in confirmed_guests if g.guest_id in guest_to_table),
        key=lambda g: (guest_to_table[g.guest_id], g.name, g.guest_id),
    )

    resolved_seats = _resolve_seat_indices(
        ordered_guests=ordered_guests,
        guest_to_table=guest_to_table,
        table_by_id=table_by_id,
        seat_index_overrides=seat_index_overrides or {},
    )

    assignments: list[SeatAssignment] = []
    churn_count = 0

    for guest in ordered_guests:
        tid = guest_to_table[guest.guest_id]
        table = table_by_id[tid]
        seat_index = resolved_seats[guest.guest_id]

        is_locked = guest.guest_id in locked_assignments
        is_manual = bool(manual_guest_ids and guest.guest_id in manual_guest_ids)
        prev_tid = previous_assignments.get(guest.guest_id)
        changed_from: Optional[str] = (
            changed_from_overrides.get(guest.guest_id)
            if changed_from_overrides and guest.guest_id in changed_from_overrides
            else None
        )

        reasons: list[str] = []
        penalties: list[str] = []

        if is_manual:
            if changed_from and changed_from in table_by_id and changed_from != tid:
                reasons.append(
                    f"Manually reassigned from {table_by_id[changed_from].label} to {table.label}."
                )
            else:
                reasons.append(f"Manually assigned to {table.label}.")

        if is_locked:
            reasons.append(f"Pinned to {table.label} by locked seating constraint.")

        total_in_group = len(group_members[guest.group_id])
        together_at_table = group_tables[guest.group_id][tid]
        distinct_tables_for_group = len(group_tables[guest.group_id])

        if total_in_group > 1:
            if together_at_table >= 2:
                reasons.append(
                    f"Placed at {table.label} with {together_at_table} of "
                    f"{total_in_group} confirmed members of {guest.group_id}."
                )
            if distinct_tables_for_group > 1:
                penalties.append(
                    f"{guest.group_id} spans {distinct_tables_for_group} tables "
                    f"({together_at_table}/{total_in_group} at {table.label})."
                )

        if guest.needs_wheelchair and table.is_wheelchair_accessible:
            reasons.append(
                f"Assigned to accessible table {table.label} due to wheelchair accessibility requirements."
            )

        if guest.is_elderly:
            comfort_pen = table_elderly_comfort_penalty(table, zone_by_id)
            if comfort_pen == 0:
                zone_name = (
                    zone_by_id[table.zone_id].name
                    if table.zone_id and table.zone_id in zone_by_id
                    else "comfortable indoor zone"
                )
                reasons.append(
                    f"Placed at {table.label} in {zone_name} (warm, draught-free) for elderly comfort."
                )
            else:
                penalties.append(
                    f"Table {table.label} does not fully meet warm/draught-free elderly comfort preference."
                )

        if prev_tid is not None and prev_tid in table_by_id:
            if prev_tid == tid:
                reasons.append(
                    f"Kept at previous table {table.label} to minimize seating disruption."
                )
            else:
                churn_count += 1
                changed_from = prev_tid
                prev_label = table_by_id[prev_tid].label
                penalties.append(
                    f"Moved from {prev_label} to {table.label} during re-optimization."
                )

        if not reasons:
            reasons.append(
                f"Assigned to {table.label} with balanced table occupancy and zero conflicts."
            )

        assignments.append(
            SeatAssignment(
                plan_id=plan_id,
                event_id=event_id,
                guest_id=guest.guest_id,
                table_id=tid,
                seat_index=seat_index,
                is_locked=is_locked,
                is_manual=is_manual,
                changed_from_table_id=changed_from,
                reasons=reasons,
                soft_penalties=penalties,
            )
        )

    soft_metrics = compute_soft_metrics(
        tables=tables,
        zones=zones,
        confirmed_guests=confirmed_guests,
        guest_to_table=guest_to_table,
        previous_assignments=previous_assignments,
        weights=weights or OptimizerWeights(),
    )
    return assignments, churn_count, soft_metrics


def build_plan_summary(
    *,
    tables: list[VenueTable],
    confirmed_count: int,
    assigned_count: int,
    table_counts: Counter[str],
    solver_status: PlanStatus,
    objective_score: Optional[float],
    recomputed_objective_score: Optional[float],
    group_cohesion_pct: float,
    group_split_count: int,
    elderly_comfort_pct: float,
    stability_pct: float,
    execution_time_ms: float,
    optimality_proven: bool,
    num_variables: int,
    num_constraints: int,
    churn_count: int,
) -> SeatingPlanSummary:
    """Build structured plan summary including per-table occupancy statistics."""
    total_available_seats = sum(t.capacity for t in tables)
    occupancy_pct = (
        round((assigned_count / total_available_seats) * 100.0, 2)
        if total_available_seats > 0
        else 0.0
    )

    table_occupancies = [
        TableOccupancy(
            table_id=t.table_id,
            label=t.label,
            capacity=t.capacity,
            assigned_count=table_counts.get(t.table_id, 0),
            utilization_pct=round((table_counts.get(t.table_id, 0) / t.capacity) * 100.0, 2),
        )
        for t in sorted(tables, key=lambda tbl: (tbl.label, tbl.table_id))
    ]
    tables_used = sum(1 for occ in table_occupancies if occ.assigned_count > 0)

    return SeatingPlanSummary(
        total_confirmed_guests=confirmed_count,
        assigned_guests=assigned_count,
        unassigned_guests=max(0, confirmed_count - assigned_count),
        tables_used=tables_used,
        total_tables=len(tables),
        total_available_seats=total_available_seats,
        occupancy_pct=occupancy_pct,
        table_occupancies=table_occupancies,
        solver_status=solver_status,
        objective_score=objective_score,
        recomputed_objective_score=recomputed_objective_score,
        group_cohesion_pct=group_cohesion_pct,
        group_split_count=group_split_count,
        elderly_comfort_pct=elderly_comfort_pct,
        stability_pct=stability_pct,
        execution_time_ms=round(execution_time_ms, 2),
        optimality_proven=optimality_proven,
        num_variables=num_variables,
        num_constraints=num_constraints,
        churn_count=churn_count,
    )
