"""Tests for InMemoryRepository CRUD, individual SeatAssignment records, and pagination."""

import pytest

from app.db.memory import InMemoryRepository
from app.models.domain import (
    Event,
    Guest,
    GuestConflict,
    PlanStatus,
    SeatAssignment,
    SeatingPlan,
    VenueTable,
)


def _make_event(event_id: str = "ev1") -> Event:
    return Event(
        event_id=event_id,
        name="Meera & Kabir Wedding",
        date="2026-12-22",
        venue_name="Jaipur Courtyard",
    )


def test_event_crud_and_pagination() -> None:
    repo = InMemoryRepository()
    for i in range(5):
        repo.create_event(_make_event(f"ev{i}"))

    page1 = repo.list_events(limit=2)
    assert len(page1.items) == 2
    assert page1.next_cursor is not None

    page2 = repo.list_events(limit=2, cursor=page1.next_cursor)
    assert len(page2.items) == 2
    assert page2.next_cursor is not None

    page3 = repo.list_events(limit=2, cursor=page2.next_cursor)
    assert len(page3.items) == 1
    assert page3.next_cursor is None

    collected_ids = [e.event_id for e in page1.items + page2.items + page3.items]
    assert collected_ids == ["ev0", "ev1", "ev2", "ev3", "ev4"]


def test_invalid_cursor_raises_value_error() -> None:
    repo = InMemoryRepository()
    with pytest.raises(ValueError):
        repo.list_events(limit=10, cursor="not-a-valid-cursor")


def test_individual_seat_assignments_and_workspace_aggregation() -> None:
    repo = InMemoryRepository()
    event = repo.create_event(_make_event("ev1"))

    tables = [
        VenueTable(table_id="t1", event_id="ev1", label="T1", capacity=8),
        VenueTable(table_id="t2", event_id="ev1", label="T2", capacity=8),
    ]
    repo.put_tables("ev1", tables)

    for idx in range(3):
        repo.upsert_guest(
            Guest(
                guest_id=f"g{idx}",
                event_id="ev1",
                name=f"Guest {idx}",
                group_id="grp_a",
            )
        )

    repo.upsert_conflict(
        GuestConflict(
            conflict_id="c1",
            event_id="ev1",
            guest_a_id="g0",
            guest_b_id="g2",
        )
    )

    plan = SeatingPlan(
        plan_id="p1",
        event_id="ev1",
        version=1,
        status=PlanStatus.OPTIMAL,
        satisfaction_pct=100.0,
    )
    assignments = [
        SeatAssignment(
            plan_id="p1",
            event_id="ev1",
            guest_id="g0",
            table_id="t1",
            seat_index=0,
        ),
        SeatAssignment(
            plan_id="p1",
            event_id="ev1",
            guest_id="g1",
            table_id="t1",
            seat_index=1,
        ),
        SeatAssignment(
            plan_id="p1",
            event_id="ev1",
            guest_id="g2",
            table_id="t2",
            seat_index=0,
        ),
    ]
    saved_plan = repo.save_plan_and_assignments(plan, assignments)
    assert saved_plan.assignment_count == 3

    event.active_plan_id = "p1"
    repo.update_event(event)

    # Paginate individual SeatAssignment records
    a_page1 = repo.list_plan_assignments("ev1", "p1", limit=2)
    assert len(a_page1.items) == 2
    assert a_page1.next_cursor is not None
    a_page2 = repo.list_plan_assignments("ev1", "p1", limit=2, cursor=a_page1.next_cursor)
    assert len(a_page2.items) == 1
    assert a_page2.next_cursor is None

    # Update single assignment independently
    g2_assign = repo.get_assignment("ev1", "p1", "g2")
    assert g2_assign is not None
    g2_assign.is_locked = True
    repo.upsert_assignment(g2_assign)
    assert repo.get_assignment("ev1", "p1", "g2").is_locked is True

    workspace = repo.get_event_workspace("ev1")
    assert workspace is not None
    assert len(workspace.tables) == 2
    assert len(workspace.guests) == 3
    assert len(workspace.conflicts) == 1
    assert workspace.active_plan is not None
    assert len(workspace.active_assignments) == 3
