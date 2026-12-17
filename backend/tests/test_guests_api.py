"""Tests for guest CRUD, pagination, search/filters, and validation."""

from collections.abc import Generator
import uuid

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


def _create_event(client: TestClient) -> str:
    resp = client.post(
        "/api/v1/events",
        json={
            "name": "Meera & Kabir Reception",
            "date": "2026-12-21",
            "venue_name": "Taj Rambagh",
        },
    )
    assert resp.status_code == 201
    return resp.json()["event_id"]


def test_guest_crud_and_cascade_conflict_cleanup(client: TestClient) -> None:
    event_id = _create_event(client)

    g1_resp = client.post(
        f"/api/v1/events/{event_id}/guests",
        json={
            "name": "Dadi Savitri Sharma",
            "side": "bride",
            "group_id": "Sharma Elders",
            "rsvp_status": "confirmed",
            "is_elderly": True,
            "needs_wheelchair": True,
            "vip_tier": 3,
            "meal_tag": "Jain",
        },
    )
    assert g1_resp.status_code == 201
    g1 = g1_resp.json()
    assert uuid.UUID(g1["guest_id"])

    g2_resp = client.post(
        f"/api/v1/events/{event_id}/guests",
        json={
            "name": "Rohan Malhotra",
            "side": "groom",
            "group_id": "Malhotra Family",
            "rsvp_status": "late_rsvp",
            "meal_tag": "Vegetarian",
        },
    )
    assert g2_resp.status_code == 201
    g2 = g2_resp.json()

    # Register conflict then delete g2 and verify conflict is cleaned up
    c_resp = client.post(
        f"/api/v1/events/{event_id}/conflicts",
        json={
            "guest_a_id": g1["guest_id"],
            "guest_b_id": g2["guest_id"],
            "reason": "Old dispute",
        },
    )
    assert c_resp.status_code == 201

    patched = client.patch(
        f"/api/v1/events/{event_id}/guests/{g1['guest_id']}",
        json={"rsvp_status": "late_rsvp", "notes": "Needs aisle seat"},
    )
    assert patched.status_code == 200
    assert patched.json()["rsvp_status"] == "late_rsvp"
    assert patched.json()["notes"] == "Needs aisle seat"

    deleted = client.delete(f"/api/v1/events/{event_id}/guests/{g2['guest_id']}")
    assert deleted.status_code == 204

    conflicts_after = client.get(f"/api/v1/events/{event_id}/conflicts").json()
    assert conflicts_after["items"] == []


def test_guest_search_filters_and_pagination(client: TestClient) -> None:
    event_id = _create_event(client)

    sample = [
        ("Aarav Sharma", "bride", "Sharma Family", "confirmed", False, False, "Vegetarian"),
        ("Ananya Sharma", "bride", "Sharma Family", "confirmed", False, True, "Jain"),
        ("Bimla Sharma", "bride", "Sharma Family", "late_rsvp", True, True, "Jain"),
        ("Vikram Verma", "groom", "Verma Family", "confirmed", True, False, "Non-Veg"),
        ("Riya Verma", "groom", "Verma Family", "declined", False, False, "Vegan"),
        ("Kabir Nair", "mutual", "IIT Friends", "confirmed", False, False, "Vegetarian"),
    ]
    for name, side, group_id, rsvp, elderly, wheelchair, meal in sample:
        r = client.post(
            f"/api/v1/events/{event_id}/guests",
            json={
                "name": name,
                "side": side,
                "group_id": group_id,
                "rsvp_status": rsvp,
                "is_elderly": elderly,
                "needs_wheelchair": wheelchair,
                "meal_tag": meal,
            },
        )
        assert r.status_code == 201

    # Search + pagination across filtered subset (3 Sharmas, limit=2 -> 2 pages)
    page1 = client.get(f"/api/v1/events/{event_id}/guests?search=sharma&limit=2").json()
    assert len(page1["items"]) == 2
    assert page1["next_cursor"] is not None

    page2 = client.get(
        f"/api/v1/events/{event_id}/guests?search=sharma&limit=2&cursor={page1['next_cursor']}"
    ).json()
    assert len(page2["items"]) == 1
    assert page2["next_cursor"] is None

    # Filter by wheelchair + side
    wc = client.get(
        f"/api/v1/events/{event_id}/guests?needs_wheelchair=true&side=bride"
    ).json()
    assert len(wc["items"]) == 2

    # Filter by rsvp_status
    declined = client.get(f"/api/v1/events/{event_id}/guests?rsvp_status=declined").json()
    assert [g["name"] for g in declined["items"]] == ["Riya Verma"]


def test_guest_validation_rejects_invalid_inputs(client: TestClient) -> None:
    event_id = _create_event(client)

    # Blank name
    assert (
        client.post(
            f"/api/v1/events/{event_id}/guests",
            json={"name": "   ", "group_id": "Family"},
        ).status_code
        == 422
    )

    # Invalid RSVP status
    assert (
        client.post(
            f"/api/v1/events/{event_id}/guests",
            json={"name": "Rohan", "group_id": "Family", "rsvp_status": "maybe"},
        ).status_code
        == 422
    )

    # Invalid VIP tier
    assert (
        client.post(
            f"/api/v1/events/{event_id}/guests",
            json={"name": "Rohan", "group_id": "Family", "vip_tier": 9},
        ).status_code
        == 422
    )
