"""Tests for venue table validation and symmetric guest conflict rules."""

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


def _setup_event(client: TestClient) -> str:
    resp = client.post(
        "/api/v1/events",
        json={
            "name": "Tara & Dev Wedding",
            "date": "2026-12-23",
            "venue_name": "Jaipur Palace",
            "zones": [
                {"zone_id": "z_vip", "name": "Mandap Front", "is_warm": True},
                {"zone_id": "z_aisle", "name": "Accessible Aisle", "is_accessible_route": True},
            ],
        },
    )
    assert resp.status_code == 201
    return resp.json()["event_id"]


def _add_guest(client: TestClient, event_id: str, name: str) -> str:
    resp = client.post(
        f"/api/v1/events/{event_id}/guests",
        json={"name": name, "group_id": "Family"},
    )
    assert resp.status_code == 201
    return resp.json()["guest_id"]


def test_venue_tables_create_update_and_validation(client: TestClient) -> None:
    event_id = _setup_event(client)

    put_resp = client.put(
        f"/api/v1/events/{event_id}/tables",
        json={
            "replace": True,
            "tables": [
                {
                    "label": "VIP-01",
                    "capacity": 10,
                    "shape": "rect",
                    "x": 120.0,
                    "y": 140.0,
                    "zone_id": "z_vip",
                    "is_wheelchair_accessible": True,
                    "is_warm_comfort": True,
                    "away_from_draughts": True,
                    "vip_priority": 9,
                },
                {
                    "label": "AISLE-02",
                    "capacity": 8,
                    "shape": "round",
                    "x": 260.0,
                    "y": 240.0,
                    "zone_id": "z_aisle",
                    "is_wheelchair_accessible": True,
                },
            ],
        },
    )
    assert put_resp.status_code == 200
    tables = put_resp.json()
    assert len(tables) == 2
    t1_id = tables[0]["table_id"]

    # Update single table
    patch_resp = client.patch(
        f"/api/v1/events/{event_id}/tables/{t1_id}",
        json={"capacity": 12, "is_warm_comfort": False},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["capacity"] == 12
    assert patch_resp.json()["is_warm_comfort"] is False

    # Invalid capacity (>24 or <1)
    assert (
        client.put(
            f"/api/v1/events/{event_id}/tables",
            json={"tables": [{"label": "Bad", "capacity": 0}]},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/events/{event_id}/tables/{t1_id}",
            json={"capacity": 30},
        ).status_code
        == 422
    )

    # Invalid zone reference
    assert (
        client.put(
            f"/api/v1/events/{event_id}/tables",
            json={"tables": [{"label": "BadZone", "capacity": 8, "zone_id": "nonexistent"}]},
        ).status_code
        == 422
    )

    # Duplicate label
    assert (
        client.put(
            f"/api/v1/events/{event_id}/tables",
            json={
                "tables": [
                    {"label": "T1", "capacity": 8},
                    {"label": "t1", "capacity": 8},
                ]
            },
        ).status_code
        == 409
    )


def test_symmetric_conflict_validation_and_duplicate_prevention(client: TestClient) -> None:
    event_a = _setup_event(client)
    event_b = _setup_event(client)

    ga = _add_guest(client, event_a, "Arjun")
    gb = _add_guest(client, event_a, "Rohan")
    other_event_guest = _add_guest(client, event_b, "Outsider")

    # Self-conflict blocked
    assert (
        client.post(
            f"/api/v1/events/{event_a}/conflicts",
            json={"guest_a_id": ga, "guest_b_id": ga},
        ).status_code
        == 422
    )

    # Invalid / cross-event guest reference blocked
    assert (
        client.post(
            f"/api/v1/events/{event_a}/conflicts",
            json={"guest_a_id": ga, "guest_b_id": str(uuid.uuid4())},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/events/{event_a}/conflicts",
            json={"guest_a_id": ga, "guest_b_id": other_event_guest},
        ).status_code
        == 404
    )

    # Create valid conflict
    c_resp = client.post(
        f"/api/v1/events/{event_a}/conflicts",
        json={"guest_a_id": ga, "guest_b_id": gb, "reason": "Property feud"},
    )
    assert c_resp.status_code == 201
    conflict = c_resp.json()
    assert conflict["guest_a_id"] < conflict["guest_b_id"]

    # Duplicate in same order AND reversed order blocked with 409
    assert (
        client.post(
            f"/api/v1/events/{event_a}/conflicts",
            json={"guest_a_id": ga, "guest_b_id": gb},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/events/{event_a}/conflicts",
            json={"guest_a_id": gb, "guest_b_id": ga},
        ).status_code
        == 409
    )

    # Delete conflict
    assert (
        client.delete(
            f"/api/v1/events/{event_a}/conflicts/{conflict['conflict_id']}"
        ).status_code
        == 204
    )
    assert client.get(f"/api/v1/events/{event_a}/conflicts").json()["items"] == []
