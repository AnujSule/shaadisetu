"""Tests for Pydantic configuration and domain models."""

import uuid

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
    VenueZone,
)

EV1 = str(uuid.uuid5(uuid.NAMESPACE_DNS, "test-ev1"))
G_ALPHA = "00000000-0000-4000-8000-000000000001"
G_ZETA = "00000000-0000-4000-8000-000000000002"
T1 = str(uuid.uuid5(uuid.NAMESPACE_DNS, "test-t1"))
P1 = str(uuid.uuid5(uuid.NAMESPACE_DNS, "test-p1"))
C1 = str(uuid.uuid5(uuid.NAMESPACE_DNS, "test-c1"))
C2 = str(uuid.uuid5(uuid.NAMESPACE_DNS, "test-c2"))


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SHAADISETU_STORAGE_BACKEND", raising=False)
    monkeypatch.delenv("SHAADISETU_DATABASE_URL", raising=False)
    monkeypatch.delenv("SHAADISETU_AUTH_ENABLED", raising=False)
    settings = Settings()
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.storage_backend == "sqlite"
    assert settings.auto_migrate is True
    assert settings.auth_enabled is True
    assert "http://localhost:5173" in settings.cors_origins

    with pytest.raises(ValidationError):
        Settings(storage_backend="postgres", database_url=None)

    with pytest.raises(ValidationError):
        Settings(environment="prod", auth_enabled=False)


def test_guest_conflict_canonical_ordering_and_distinct_check() -> None:
    conflict = GuestConflict(
        conflict_id=C1,
        event_id=EV1,
        guest_a_id=G_ZETA,
        guest_b_id=G_ALPHA,
        reason="Rival cousins",
    )
    assert conflict.guest_a_id == G_ALPHA
    assert conflict.guest_b_id == G_ZETA

    with pytest.raises(ValidationError):
        GuestConflict(
            conflict_id=C2,
            event_id=EV1,
            guest_a_id=G_ALPHA,
            guest_b_id=G_ALPHA,
        )


def test_seating_plan_keeps_assignments_decoupled() -> None:
    plan = SeatingPlan(
        plan_id=P1,
        event_id=EV1,
        version=1,
        status=PlanStatus.OPTIMAL,
        satisfaction_pct=96.5,
    )
    assignment = SeatAssignment(
        plan_id=P1,
        event_id=EV1,
        guest_id=G_ALPHA,
        table_id=T1,
        seat_index=0,
        reasons=["Seated with family group"],
    )
    assert not hasattr(plan, "assignments")
    assert assignment.plan_id == plan.plan_id


def test_domain_models_validate_constraints() -> None:
    event = Event(
        event_id=EV1,
        name="Rohan & Meera Reception",
        date="2026-12-20",
        venue_name="Taj Palace Ballroom",
        zones=[VenueZone(zone_id="z1", name="VIP Front")],
    )
    table = VenueTable(
        table_id=T1,
        event_id=event.event_id,
        label="Table 1",
        capacity=10,
        zone_id="z1",
        is_wheelchair_accessible=True,
    )
    guest = Guest(
        guest_id=G_ALPHA,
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


def test_domain_rejects_invalid_uuid_date_and_capacity() -> None:
    with pytest.raises(ValidationError):
        Event(
            event_id="not-a-uuid",
            name="Bad Event",
            date="2026-12-20",
            venue_name="Hall",
        )

    with pytest.raises(ValidationError):
        Event(
            event_id=EV1,
            name="Bad Date Event",
            date="20-12-2026",
            venue_name="Hall",
        )

    with pytest.raises(ValidationError):
        VenueTable(
            table_id=T1,
            event_id=EV1,
            label="Too Big",
            capacity=50,
        )

    with pytest.raises(ValidationError):
        Guest(
            guest_id=G_ALPHA,
            event_id=EV1,
            name="   ",
            group_id="grp",
        )
