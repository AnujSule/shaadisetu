"""Tests for wedding event management API endpoints."""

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


def test_create_get_update_and_list_events(client: TestClient) -> None:
    created = client.post(
        "/api/v1/events",
        json={
            "name": "Diya & Aarav Sangeet",
            "date": "2026-12-18",
            "venue_name": "Udaipur Lake Palace",
            "zones": [
                {
                    "zone_id": "z_main",
                    "name": "Main Courtyard",
                    "is_warm": True,
                    "near_draught": False,
                    "near_stage": True,
                    "is_accessible_route": True,
                }
            ],
        },
    )
    assert created.status_code == 201
    event_data = created.json()
    event_id = event_data["event_id"]
    assert uuid.UUID(event_id)
    assert event_data["name"] == "Diya & Aarav Sangeet"

    workspace = client.get(f"/api/v1/events/{event_id}")
    assert workspace.status_code == 200
    ws_data = workspace.json()
    assert ws_data["event"]["event_id"] == event_id
    assert ws_data["summary"]["total_guests"] == 0
    assert ws_data["summary"]["total_tables"] == 0

    patched = client.patch(
        f"/api/v1/events/{event_id}",
        json={"name": "Diya & Aarav Grand Reception", "status": "active"},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Diya & Aarav Grand Reception"
    assert patched.json()["status"] == "active"


def test_list_events_pagination_and_not_found(client: TestClient) -> None:
    created_ids = []
    for i in range(5):
        resp = client.post(
            "/api/v1/events",
            json={
                "name": f"Wedding {i}",
                "date": "2026-12-20",
                "venue_name": "Royal Hall",
            },
        )
        assert resp.status_code == 201
        created_ids.append(resp.json()["event_id"])

    p1 = client.get("/api/v1/events?limit=2").json()
    assert len(p1["items"]) == 2
    assert p1["next_cursor"] is not None

    p2 = client.get(f"/api/v1/events?limit=2&cursor={p1['next_cursor']}").json()
    assert len(p2["items"]) == 2
    assert p2["next_cursor"] is not None

    p3 = client.get(f"/api/v1/events?limit=2&cursor={p2['next_cursor']}").json()
    assert len(p3["items"]) == 1
    assert p3["next_cursor"] is None

    all_ids = [item["event_id"] for item in p1["items"] + p2["items"] + p3["items"]]
    assert set(all_ids) == set(created_ids)

    missing_uuid = str(uuid.uuid4())
    assert client.get(f"/api/v1/events/{missing_uuid}").status_code == 404
    assert client.get("/api/v1/events/not-a-uuid").status_code == 422
