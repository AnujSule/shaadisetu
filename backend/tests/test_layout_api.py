"""Tests for the Phase 4 venue floor-plan layout API and placement validation."""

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


def _create_event(client: TestClient) -> str:
    resp = client.post(
        "/api/v1/events",
        json={
            "name": "Canvas Test Wedding",
            "date": "2026-11-11",
            "venue_name": "Test Hall",
            "venue_width": 1000.0,
            "venue_height": 800.0,
            "grid_size": 10.0,
            "zones": [
                {
                    "zone_id": "z_main",
                    "name": "Main Hall",
                    "x": 40.0,
                    "y": 200.0,
                    "width": 900.0,
                    "height": 560.0,
                }
            ],
            "fixtures": [
                {
                    "fixture_id": "stage",
                    "kind": "stage",
                    "label": "Stage",
                    "x": 400.0,
                    "y": 20.0,
                    "width": 200.0,
                    "height": 100.0,
                }
            ],
        },
    )
    assert resp.status_code == 201
    return resp.json()["event_id"]


def _put_two_tables(client: TestClient, event_id: str) -> list[dict]:
    resp = client.put(
        f"/api/v1/events/{event_id}/tables",
        json={
            "replace": True,
            "tables": [
                {
                    "label": "T1",
                    "capacity": 8,
                    "shape": "round",
                    "x": 200.0,
                    "y": 400.0,
                    "zone_id": "z_main",
                },
                {
                    "label": "T2",
                    "capacity": 8,
                    "shape": "round",
                    "x": 500.0,
                    "y": 400.0,
                    "zone_id": "z_main",
                },
            ],
        },
    )
    assert resp.status_code == 200
    return resp.json()


def test_tables_receive_canvas_geometry_defaults(client: TestClient) -> None:
    event_id = _create_event(client)
    tables = _put_two_tables(client, event_id)

    for table in tables:
        # Round capacity-8 default footprint: max(80, 56 + 6*8) = 104 on both axes.
        assert table["width"] == 104.0
        assert table["height"] == 104.0
        assert table["rotation_deg"] == 0.0
        assert table["purpose"] == "standard"

    rect = client.put(
        f"/api/v1/events/{event_id}/tables",
        json={
            "replace": False,
            "tables": [
                {
                    "label": "HEAD",
                    "capacity": 10,
                    "shape": "rect",
                    "x": 800.0,
                    "y": 600.0,
                    "purpose": "head",
                    "rotation_deg": 45.0,
                }
            ],
        },
    ).json()[0]
    assert rect["width"] == 200.0
    assert rect["height"] == 90.0
    assert rect["purpose"] == "head"
    assert rect["rotation_deg"] == 45.0


def test_get_layout_returns_full_floor_plan(client: TestClient) -> None:
    event_id = _create_event(client)
    _put_two_tables(client, event_id)

    layout = client.get(f"/api/v1/events/{event_id}/layout").json()
    assert layout["venue_width"] == 1000.0
    assert layout["venue_height"] == 800.0
    assert layout["grid_size"] == 10.0
    assert [z["zone_id"] for z in layout["zones"]] == ["z_main"]
    assert [f["fixture_id"] for f in layout["fixtures"]] == ["stage"]
    assert len(layout["tables"]) == 2
    assert layout["issues"] == []


def test_seeded_demo_venue_has_no_placement_errors(client: TestClient) -> None:
    event_id = client.post("/api/v1/events/seed-demo").json()["event_id"]
    layout = client.get(f"/api/v1/events/{event_id}/layout").json()

    assert layout["venue_width"] == 2200.0
    assert layout["venue_height"] == 1500.0
    assert len(layout["tables"]) == 44
    assert len(layout["fixtures"]) >= 15
    kinds = {f["kind"] for f in layout["fixtures"]}
    assert {"wall", "entrance", "exit", "mandap", "dance_floor", "buffet", "pathway"} <= kinds

    errors = [i for i in layout["issues"] if i["severity"] == "error"]
    assert errors == [], errors


def test_put_layout_persists_geometry_and_rejects_overlap(client: TestClient) -> None:
    event_id = _create_event(client)
    tables = _put_two_tables(client, event_id)
    t1, t2 = tables[0]["table_id"], tables[1]["table_id"]

    moved = client.put(
        f"/api/v1/events/{event_id}/layout",
        json={
            "grid_size": 25.0,
            "tables": [{"table_id": t1, "x": 300.0, "y": 500.0, "rotation_deg": 30.0}],
        },
    )
    assert moved.status_code == 200
    body = moved.json()
    assert body["grid_size"] == 25.0
    saved = next(t for t in body["tables"] if t["table_id"] == t1)
    assert (saved["x"], saved["y"], saved["rotation_deg"]) == (300.0, 500.0, 30.0)

    # Dropping T1 on top of T2 is refused and leaves the stored geometry untouched.
    overlap = client.put(
        f"/api/v1/events/{event_id}/layout",
        json={"tables": [{"table_id": t1, "x": 510.0, "y": 400.0}]},
    )
    assert overlap.status_code == 422
    assert "overlap" in overlap.json()["detail"].lower()
    still = client.get(f"/api/v1/events/{event_id}/layout").json()
    assert next(t for t in still["tables"] if t["table_id"] == t1)["x"] == 300.0

    # Pushing a table past the venue edge is refused too.
    oob = client.put(
        f"/api/v1/events/{event_id}/layout",
        json={"tables": [{"table_id": t2, "x": 990.0, "y": 400.0}]},
    )
    assert oob.status_code == 422
    assert "beyond" in oob.json()["detail"].lower()

    # A table may not be parked on a blocking fixture (the stage).
    on_stage = client.put(
        f"/api/v1/events/{event_id}/layout",
        json={"tables": [{"table_id": t2, "x": 500.0, "y": 70.0}]},
    )
    assert on_stage.status_code == 422
    assert "stage" in on_stage.json()["detail"].lower()

    # ...unless the organizer explicitly overrides validation.
    forced = client.put(
        f"/api/v1/events/{event_id}/layout",
        json={
            "enforce_validation": False,
            "tables": [{"table_id": t2, "x": 500.0, "y": 70.0}],
        },
    )
    assert forced.status_code == 200
    assert any(i["code"] == "LAYOUT_TABLE_BLOCKED_BY_FIXTURE" for i in forced.json()["issues"])


def test_validate_layout_is_a_dry_run(client: TestClient) -> None:
    event_id = _create_event(client)
    tables = _put_two_tables(client, event_id)
    t1 = tables[0]["table_id"]

    resp = client.post(
        f"/api/v1/events/{event_id}/layout/validate",
        json={"tables": [{"table_id": t1, "x": 505.0, "y": 400.0}]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_valid"] is False
    assert body["error_count"] >= 1
    assert any(i["code"] == "LAYOUT_TABLE_OVERLAP" for i in body["issues"])

    # Nothing was written.
    layout = client.get(f"/api/v1/events/{event_id}/layout").json()
    assert next(t for t in layout["tables"] if t["table_id"] == t1)["x"] == 200.0

    clean = client.post(
        f"/api/v1/events/{event_id}/layout/validate",
        json={"tables": [{"table_id": t1, "x": 220.0, "y": 600.0}]},
    ).json()
    assert clean["is_valid"] is True
    assert clean["error_count"] == 0


def test_table_outside_its_zone_is_a_warning_not_an_error(client: TestClient) -> None:
    event_id = _create_event(client)
    resp = client.patch(
        f"/api/v1/events/{event_id}",
        json={
            "zones": [
                {
                    "zone_id": "z_main",
                    "name": "Main Hall",
                    "x": 0.0,
                    "y": 0.0,
                    "width": 300.0,
                    "height": 300.0,
                }
            ]
        },
    )
    assert resp.status_code == 200
    _put_two_tables(client, event_id)

    layout = client.get(f"/api/v1/events/{event_id}/layout").json()
    warnings = [i for i in layout["issues"] if i["severity"] == "warning"]
    assert any(i["code"] == "LAYOUT_TABLE_OUTSIDE_ZONE" for i in warnings)
    assert [i for i in layout["issues"] if i["severity"] == "error"] == []


def test_layout_snapshots_save_and_restore(client: TestClient) -> None:
    event_id = _create_event(client)
    tables = _put_two_tables(client, event_id)
    t1 = tables[0]["table_id"]

    created = client.post(
        f"/api/v1/events/{event_id}/layout/snapshots",
        json={"name": "Baraat arrangement", "description": "Before the sangeet reshuffle"},
    )
    assert created.status_code == 201
    snapshot_id = created.json()["snapshot_id"]
    assert len(created.json()["tables"]) == 2

    listing = client.get(f"/api/v1/events/{event_id}/layout/snapshots").json()
    assert [s["snapshot_id"] for s in listing["items"]] == [snapshot_id]

    client.put(
        f"/api/v1/events/{event_id}/layout",
        json={
            "grid_size": 50.0,
            "tables": [{"table_id": t1, "x": 150.0, "y": 650.0, "rotation_deg": 90.0}],
        },
    )
    assert client.get(f"/api/v1/events/{event_id}/layout").json()["grid_size"] == 50.0

    restored = client.post(
        f"/api/v1/events/{event_id}/layout/snapshots/{snapshot_id}/restore"
    )
    assert restored.status_code == 200
    body = restored.json()
    assert body["grid_size"] == 10.0
    saved = next(t for t in body["tables"] if t["table_id"] == t1)
    assert (saved["x"], saved["y"], saved["rotation_deg"]) == (200.0, 400.0, 0.0)

    assert (
        client.delete(
            f"/api/v1/events/{event_id}/layout/snapshots/{snapshot_id}"
        ).status_code
        == 204
    )
    assert client.get(f"/api/v1/events/{event_id}/layout/snapshots").json()["items"] == []
    assert (
        client.post(
            f"/api/v1/events/{event_id}/layout/snapshots/{snapshot_id}/restore"
        ).status_code
        == 404
    )


def test_delete_table_refuses_while_guests_are_seated(client: TestClient) -> None:
    event_id = _create_event(client)
    tables = _put_two_tables(client, event_id)
    t1, t2 = tables[0]["table_id"], tables[1]["table_id"]

    for name in ("Asha", "Bela", "Chetan"):
        assert (
            client.post(
                f"/api/v1/events/{event_id}/guests",
                json={"name": name, "group_id": "Fam", "rsvp_status": "confirmed"},
            ).status_code
            == 201
        )

    opt = client.post(
        f"/api/v1/events/{event_id}/optimize",
        json={"time_limit_sec": 10.0, "random_seed": 7},
    ).json()
    assert opt["status"] in ("optimal", "feasible")
    occupied = {a["table_id"] for a in opt["assignments"]}
    seated_table = next(iter(occupied))
    empty_table = t2 if seated_table == t1 else t1

    blocked = client.delete(f"/api/v1/events/{event_id}/tables/{seated_table}")
    assert blocked.status_code == 409
    assert "seated guests" in blocked.json()["detail"]
    assert len(client.get(f"/api/v1/events/{event_id}/tables").json()["items"]) == 2

    if empty_table not in occupied:
        ok = client.delete(f"/api/v1/events/{event_id}/tables/{empty_table}")
        assert ok.status_code == 200
        assert ok.json() == {
            "table_id": empty_table,
            "deleted": True,
            "remaining_tables": 1,
        }
        assert len(client.get(f"/api/v1/events/{event_id}/tables").json()["items"]) == 1
