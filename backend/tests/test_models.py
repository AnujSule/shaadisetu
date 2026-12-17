"""Tests for Pydantic configuration and domain models."""

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.models.domain import (
    Event,
    Guest,
    GuestConflict,
    PlanStatus,
    RsvpStatus,
    SeatAssignment,
    SeatingPlan,
    Side,
    VenueTable,
)


def test_settings_defaults() -> None:
    settings = Settings()
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.storage_backend == "memory"
    assert "http://localhost:5173" in settings.cors_origins


def test_guest_conflict_canonical_ordering_and_distinct_check() -> None:
    conflict = GuestConflict(
        conflict_id="c1",
        event_id="ev1",
        guest_a_id="g_zeta",
        guest_b_id="g_alpha",
        reason="Rival cousins",
    )
    assert conflict.guest_a_id == "g_alpha"
    assert conflict.guest_b_id == "g_zeta"

    with pytest.raises(ValidationError):
        GuestConflict(
            conflict_id="c2",
            event_id="ev1",
            guest_a_id="g1",
            guest_b_id="g1",
        )


def test_seating_plan_keeps_assignments_decoupled() -> None:
    plan = SeatingPlan(
        plan_id="p1",
        event_id="ev1",
        version=1,
        status=PlanStatus.OPTIMAL,
        satisfaction_pct=96.5,
    )
    assignment = SeatAssignment(
        plan_id="p1",
        event_id="ev1",
        guest_id="g1",
        table_id="t1",
        seat_index=0,
        reasons=["Seated with family group"],
    )
    assert not hasattr(plan, "assignments")
    assert assignment.plan_id == plan.plan_id


def test_domain_models_validate_constraints() -> None:
    event = Event(
        event_id="ev1",
        name="Rohan & Meera Reception",
        date="2026-12-20",
        venue_name="Taj Palace Ballroom",
    )
    table = VenueTable(
        table_id="t1",
        event_id=event.event_id,
        label="Table 1",
        capacity=10,
        is_wheelchair_accessible=True,
    )
    guest = Guest(
        guest_id="g1",
        event_id=event.event_id,
        name="Dadi Ji",
        side=Side.BRIDE,
        group_id="sharma_elders",
        rsvp_status=RsvpStatus.CONFIRMED,
        is_elderly=True,
        needs_wheelchair=True,
    )
    assert table.capacity == 10
    assert guest.needs_wheelchair is True
