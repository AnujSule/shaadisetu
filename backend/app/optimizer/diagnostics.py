"""Pre-flight feasibility diagnostics and independent post-solve validation."""

from collections import Counter, defaultdict

from app.models.domain import (
    DiagnosticItem,
    Event,
    Guest,
    GuestConflict,
    RsvpStatus,
    SeatAssignment,
    VenueTable,
)


def run_preflight_diagnostics(
    *,
    event: Event,
    tables: list[VenueTable],
    confirmed_guests: list[Guest],
    conflicts: list[GuestConflict],
    locked_assignments: dict[str, str],
) -> tuple[list[DiagnosticItem], bool]:
    """Check reliable structural infeasibility conditions before invoking CP-SAT.

    Returns ``(diagnostics, has_blocking_error)``.
    Only marks ``has_blocking_error=True`` when a hard constraint impossibility
    is mathematically established from the input data.
    """
    diagnostics: list[DiagnosticItem] = []
    has_error = False

    table_by_id = {t.table_id: t for t in tables}
    guest_by_id = {g.guest_id: g for g in confirmed_guests}

    # Cross-event guard
    foreign_tables = [t.table_id for t in tables if t.event_id != event.event_id]
    if foreign_tables:
        has_error = True
        diagnostics.append(
            DiagnosticItem(
                code="CROSS_EVENT_TABLE",
                severity="error",
                message="One or more tables belong to a different event.",
                details={"table_ids": foreign_tables},
            )
        )

    foreign_guests = [g.guest_id for g in confirmed_guests if g.event_id != event.event_id]
    if foreign_guests:
        has_error = True
        diagnostics.append(
            DiagnosticItem(
                code="CROSS_EVENT_GUEST",
                severity="error",
                message="One or more guests belong to a different event.",
                details={"guest_ids": foreign_guests},
            )
        )

    if not confirmed_guests:
        return diagnostics, has_error

    if not tables:
        has_error = True
        diagnostics.append(
            DiagnosticItem(
                code="NO_TABLES_CONFIGURED",
                severity="error",
                message="No venue tables are configured to seat confirmed guests.",
                details={"confirmed_guests": len(confirmed_guests)},
            )
        )
        return diagnostics, has_error

    total_capacity = sum(t.capacity for t in tables)
    if len(confirmed_guests) > total_capacity:
        has_error = True
        diagnostics.append(
            DiagnosticItem(
                code="INSUFFICIENT_TOTAL_CAPACITY",
                severity="error",
                message=(
                    f"{len(confirmed_guests)} confirmed guests exceed total venue "
                    f"seating capacity ({total_capacity} seats across {len(tables)} tables)."
                ),
                details={
                    "confirmed_guests": len(confirmed_guests),
                    "total_capacity": total_capacity,
                    "deficit": len(confirmed_guests) - total_capacity,
                },
            )
        )

    wheelchair_guests = [g for g in confirmed_guests if g.needs_wheelchair]
    accessible_tables = [t for t in tables if t.is_wheelchair_accessible]
    accessible_capacity = sum(t.capacity for t in accessible_tables)
    if len(wheelchair_guests) > accessible_capacity:
        has_error = True
        diagnostics.append(
            DiagnosticItem(
                code="INSUFFICIENT_WHEELCHAIR_CAPACITY",
                severity="error",
                message=(
                    f"{len(wheelchair_guests)} confirmed guests require wheelchair access, "
                    f"but accessible tables only provide {accessible_capacity} seats."
                ),
                details={
                    "wheelchair_guests": len(wheelchair_guests),
                    "accessible_capacity": accessible_capacity,
                    "accessible_tables": len(accessible_tables),
                },
            )
        )

    # Validate locked assignments
    locked_per_table: dict[str, list[Guest]] = defaultdict(list)
    for guest_id, table_id in locked_assignments.items():
        if guest_id not in guest_by_id:
            # Non-confirmed or missing guest cannot hold a seat
            has_error = True
            diagnostics.append(
                DiagnosticItem(
                    code="LOCKED_GUEST_INVALID",
                    severity="error",
                    message=f"Locked assignment references non-confirmed or unknown guest '{guest_id}'.",
                    details={"guest_id": guest_id, "table_id": table_id},
                )
            )
            continue
        if table_id not in table_by_id:
            has_error = True
            diagnostics.append(
                DiagnosticItem(
                    code="LOCKED_TABLE_INVALID",
                    severity="error",
                    message=f"Locked assignment references unknown table '{table_id}'.",
                    details={"guest_id": guest_id, "table_id": table_id},
                )
            )
            continue

        guest = guest_by_id[guest_id]
        table = table_by_id[table_id]
        locked_per_table[table_id].append(guest)

        if guest.needs_wheelchair and not table.is_wheelchair_accessible:
            has_error = True
            diagnostics.append(
                DiagnosticItem(
                    code="LOCKED_WHEELCHAIR_INACCESSIBLE",
                    severity="error",
                    message=(
                        f"Wheelchair guest '{guest.name}' is locked to non-accessible "
                        f"table '{table.label}'."
                    ),
                    details={"guest_id": guest_id, "table_id": table_id},
                )
            )

    for table_id, locked_guests in locked_per_table.items():
        table = table_by_id[table_id]
        if len(locked_guests) > table.capacity:
            has_error = True
            diagnostics.append(
                DiagnosticItem(
                    code="LOCKED_CAPACITY_EXCEEDED",
                    severity="error",
                    message=(
                        f"{len(locked_guests)} locked guests exceed table '{table.label}' "
                        f"capacity ({table.capacity})."
                    ),
                    details={
                        "table_id": table_id,
                        "locked_count": len(locked_guests),
                        "capacity": table.capacity,
                    },
                )
            )

    # Check if conflicting guests are locked to the exact same table
    for conflict in conflicts:
        ta = locked_assignments.get(conflict.guest_a_id)
        tb = locked_assignments.get(conflict.guest_b_id)
        if ta is not None and ta == tb and ta in table_by_id:
            has_error = True
            ga = guest_by_id.get(conflict.guest_a_id)
            gb = guest_by_id.get(conflict.guest_b_id)
            diagnostics.append(
                DiagnosticItem(
                    code="CONFLICTING_LOCKED_ASSIGNMENTS",
                    severity="error",
                    message=(
                        f"Conflicting guests '{ga.name if ga else conflict.guest_a_id}' and "
                        f"'{gb.name if gb else conflict.guest_b_id}' are both locked to "
                        f"table '{table_by_id[ta].label}'."
                    ),
                    details={
                        "conflict_id": conflict.conflict_id,
                        "table_id": ta,
                        "guest_a_id": conflict.guest_a_id,
                        "guest_b_id": conflict.guest_b_id,
                    },
                )
            )

    # Informational note if any family/group exceeds max table size (soft split expected)
    max_cap = max(t.capacity for t in tables)
    group_counts = Counter(g.group_id for g in confirmed_guests)
    oversized_groups = {grp: cnt for grp, cnt in group_counts.items() if cnt > max_cap}
    if oversized_groups:
        diagnostics.append(
            DiagnosticItem(
                code="GROUP_EXCEEDS_MAX_TABLE_CAPACITY",
                severity="info",
                message=(
                    f"{len(oversized_groups)} group(s) exceed maximum single-table capacity "
                    f"({max_cap}) and will span multiple tables."
                ),
                details={"groups": oversized_groups, "max_table_capacity": max_cap},
            )
        )

    return diagnostics, has_error


def validate_solution(
    *,
    event: Event,
    tables: list[VenueTable],
    all_guests: list[Guest],
    conflicts: list[GuestConflict],
    locked_assignments: dict[str, str],
    assignments: list[SeatAssignment],
    require_full_assignment: bool = True,
) -> list[DiagnosticItem]:
    """Independently verify all 7 hard constraints against extracted assignments.

    ``require_full_assignment`` stays ``True`` for solver output and plan activation,
    where every confirmed guest must hold a seat. The interactive canvas passes
    ``False`` while an organizer is rearranging guests, so a plan may temporarily
    hold unseated confirmed guests without every other constraint being skipped.
    """
    violations: list[DiagnosticItem] = []

    guest_by_id = {g.guest_id: g for g in all_guests}
    confirmed_ids = {
        g.guest_id for g in all_guests if g.rsvp_status == RsvpStatus.CONFIRMED
    }
    table_by_id = {t.table_id: t for t in tables}

    assigned_by_guest: dict[str, str] = {}
    table_counts: Counter[str] = Counter()
    used_seat_slots: set[tuple[str, int]] = set()

    for guest in all_guests:
        if guest.event_id != event.event_id:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_CROSS_EVENT_GUEST",
                    severity="error",
                    message=(
                        f"Guest '{guest.name}' belongs to foreign event '{guest.event_id}'."
                    ),
                )
            )

    for table in tables:
        if table.event_id != event.event_id:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_CROSS_EVENT_TABLE",
                    severity="error",
                    message=(
                        f"Table '{table.label}' belongs to foreign event '{table.event_id}'."
                    ),
                )
            )

    for item in assignments:
        if item.event_id != event.event_id:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_CROSS_EVENT_ASSIGNMENT",
                    severity="error",
                    message=f"Assignment references foreign event '{item.event_id}'.",
                )
            )
            continue

        if item.guest_id not in guest_by_id:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_UNKNOWN_GUEST",
                    severity="error",
                    message=f"Assignment references unknown guest '{item.guest_id}'.",
                )
            )
            continue

        guest = guest_by_id[item.guest_id]
        if guest.rsvp_status != RsvpStatus.CONFIRMED:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_UNCONFIRMED_GUEST_ASSIGNED",
                    severity="error",
                    message=(
                        f"Non-confirmed guest '{guest.name}' ({guest.rsvp_status.value}) "
                        "received an assignment."
                    ),
                )
            )

        if item.table_id not in table_by_id or table_by_id[item.table_id].event_id != event.event_id:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_UNKNOWN_TABLE",
                    severity="error",
                    message=f"Assignment references unknown or foreign table '{item.table_id}'.",
                )
            )
            continue

        if item.guest_id in assigned_by_guest:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_DUPLICATE_GUEST_ASSIGNMENT",
                    severity="error",
                    message=f"Guest '{guest.name}' assigned more than once.",
                )
            )
            continue

        assigned_by_guest[item.guest_id] = item.table_id
        table_counts[item.table_id] += 1

        table = table_by_id[item.table_id]
        if item.seat_index < 0 or item.seat_index >= table.capacity:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_SEAT_INDEX_OUT_OF_BOUNDS",
                    severity="error",
                    message=(
                        f"Seat index {item.seat_index} at table '{table.label}' "
                        f"is outside [0, {table.capacity - 1}]."
                    ),
                )
            )
        slot = (item.table_id, item.seat_index)
        if slot in used_seat_slots:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_DUPLICATE_SEAT_INDEX",
                    severity="error",
                    message=(
                        f"Duplicate seat index {item.seat_index} at table '{table.label}'."
                    ),
                )
            )
        else:
            used_seat_slots.add(slot)

        if guest.needs_wheelchair and not table.is_wheelchair_accessible:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_WHEELCHAIR_VIOLATED",
                    severity="error",
                    message=f"Wheelchair guest '{guest.name}' seated at inaccessible table '{table.label}'.",
                )
            )

    missing_confirmed = confirmed_ids - set(assigned_by_guest.keys())
    if missing_confirmed and require_full_assignment:
        violations.append(
            DiagnosticItem(
                code="VALIDATION_UNASSIGNED_CONFIRMED_GUESTS",
                severity="error",
                message=f"{len(missing_confirmed)} confirmed guest(s) have no assignment.",
                details={"guest_ids": sorted(missing_confirmed)},
            )
        )

    for table_id, count in table_counts.items():
        table = table_by_id[table_id]
        if count > table.capacity:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_CAPACITY_EXCEEDED",
                    severity="error",
                    message=f"Table '{table.label}' assigned {count} > capacity {table.capacity}.",
                )
            )

    for conflict in conflicts:
        ta = assigned_by_guest.get(conflict.guest_a_id)
        tb = assigned_by_guest.get(conflict.guest_b_id)
        if ta is not None and ta == tb:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_CONFLICT_VIOLATED",
                    severity="error",
                    message=(
                        f"Conflicting guests '{conflict.guest_a_id}' and "
                        f"'{conflict.guest_b_id}' assigned to same table '{ta}'."
                    ),
                )
            )

    for guest_id, locked_table_id in locked_assignments.items():
        if assigned_by_guest.get(guest_id) != locked_table_id:
            violations.append(
                DiagnosticItem(
                    code="VALIDATION_LOCKED_ASSIGNMENT_VIOLATED",
                    severity="error",
                    message=(
                        f"Locked guest '{guest_id}' expected at '{locked_table_id}', "
                        f"got '{assigned_by_guest.get(guest_id)}'."
                    ),
                )
            )

    return violations
