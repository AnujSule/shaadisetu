"""Tests for deterministic 400-guest demo seeding and idempotency."""

from collections.abc import Generator

from fastapi.testclient import TestClient
import pytest

from app.db import get_repository
from app.main import create_app


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    get_repository.cache_clear()
    app = create_app()
    with TestClient(app) as tc:
        yield tc
    get_repository.cache_clear()


def test_demo_seed_generates_consistent_400_guest_dataset(client: TestClient) -> None:
    seed_resp = client.post("/api/v1/events/seed-demo")
    assert seed_resp.status_code == 200
    payload = seed_resp.json()

    assert payload["created"] is True
    assert payload["guests_count"] == 400
    assert payload["tables_count"] == 44
    assert payload["conflicts_count"] == 15

    event_id = payload["event_id"]
    ws = client.get(f"/api/v1/events/{event_id}").json()

    guests = ws["guests"]
    tables = ws["tables"]
    conflicts = ws["conflicts"]
    summary = ws["summary"]

    assert len(guests) == 400
    assert len({(g["group_id"], g["name"]) for g in guests}) == 400
    assert len(tables) == 44
    assert len(conflicts) == 15

    # Sides, groups, elderly, wheelchair, dietary tags, RSVP statuses
    sides = {g["side"] for g in guests}
    assert sides == {"bride", "groom", "mutual"}

    rsvps = {g["rsvp_status"] for g in guests}
    assert rsvps == {"confirmed", "late_rsvp", "declined"}

    meals = {g["meal_tag"] for g in guests}
    assert {"Vegetarian", "Jain", "Vegan", "Gluten-Free", "Non-Veg"}.issubset(meals)

    assert summary["group_count"] >= 40
    assert summary["elderly_guests"] > 30
    assert summary["wheelchair_guests"] > 5
    assert summary["wheelchair_guests"] <= summary["accessible_capacity"]
    assert (
        summary["confirmed_guests"] + summary["late_rsvp_guests"]
        <= summary["total_capacity"]
    )

    # All conflict guest IDs belong to the seeded 400 guests
    guest_ids = {g["guest_id"] for g in guests}
    for conflict in conflicts:
        assert conflict["guest_a_id"] in guest_ids
        assert conflict["guest_b_id"] in guest_ids
        assert conflict["guest_a_id"] < conflict["guest_b_id"]


def test_repeated_seed_requests_are_idempotent(client: TestClient) -> None:
    first = client.post("/api/v1/events/seed-demo").json()
    second = client.post("/api/v1/events/seed-demo").json()

    assert first["created"] is True
    assert second["created"] is False
    assert first["event_id"] == second["event_id"]

    events = client.get("/api/v1/events").json()["items"]
    assert len(events) == 1

    ws = client.get(f"/api/v1/events/{first['event_id']}").json()
    assert len(ws["guests"]) == 400
    assert len(ws["tables"]) == 44
    assert len(ws["conflicts"]) == 15


def test_seed_is_deterministic_for_same_seed_across_fresh_apps() -> None:
    get_repository.cache_clear()
    app1 = create_app()
    with TestClient(app1) as c1:
        ev1 = c1.post("/api/v1/events/seed-demo?seed=42").json()["event_id"]
        ws1 = c1.get(f"/api/v1/events/{ev1}").json()

    get_repository.cache_clear()
    app2 = create_app()
    with TestClient(app2) as c2:
        ev2 = c2.post("/api/v1/events/seed-demo?seed=42").json()["event_id"]
        ws2 = c2.get(f"/api/v1/events/{ev2}").json()

    assert ev1 == ev2
    assert [g["guest_id"] for g in ws1["guests"]] == [
        g["guest_id"] for g in ws2["guests"]
    ]
    assert [g["name"] for g in ws1["guests"]] == [g["name"] for g in ws2["guests"]]
    get_repository.cache_clear()
