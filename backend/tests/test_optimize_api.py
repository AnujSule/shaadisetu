"""API integration tests for /optimize and /plans endpoints including 400-guest demo."""

from collections.abc import Generator
import uuid

from fastapi.testclient import TestClient
import pytest

from app.db import get_repository
from app.main import create_app
from app.models.domain import Guest, GuestConflict, RsvpStatus, VenueTable
from app.optimizer.diagnostics import validate_solution


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    get_repository.cache_clear()
    app = create_app()
    with TestClient(app) as tc:
        yield tc
    get_repository.cache_clear()


def test_optimize_endpoint_persists_valid_plan_and_retrieves_it(client: TestClient) -> None:
    ev = client.post(
        "/api/v1/events",
        json={"name": "Priya & Dev Wedding", "date": "2026-12-22", "venue_name": "Palace"},
    ).json()
    ev_id = ev["event_id"]

    tables = client.put(
        f"/api/v1/events/{ev_id}/tables",
        json={
            "tables": [
                {"label": "T1", "capacity": 4, "is_wheelchair_accessible": True},
                {"label": "T2", "capacity": 4, "is_wheelchair_accessible": False},
            ]
        },
    ).json()

    g1 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Dadi Ji", "group_id": "Elders", "needs_wheelchair": True, "is_elderly": True},
    ).json()
    g2 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Aarav", "group_id": "Elders"},
    ).json()
    g_late = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Late Guest", "group_id": "Friends", "rsvp_status": "late_rsvp"},
    ).json()

    opt_resp = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"time_limit_sec": 5.0, "random_seed": 42},
    )
    assert opt_resp.status_code == 200
    body = opt_resp.json()
    assert body["status"] == "optimal"
    assert body["persisted"] is True
    plan_id = body["plan"]["plan_id"]
    assert body["summary"]["total_confirmed_guests"] == 2
    assert body["summary"]["assigned_guests"] == 2

    assigned_guests = {a["guest_id"]: a["table_id"] for a in body["assignments"]}
    assert set(assigned_guests.keys()) == {g1["guest_id"], g2["guest_id"]}
    assert g_late["guest_id"] not in assigned_guests
    assert assigned_guests[g1["guest_id"]] == tables[0]["table_id"]

    # Retrieve persisted plan list & detail
    plans_list = client.get(f"/api/v1/events/{ev_id}/plans").json()
    assert len(plans_list["items"]) == 1
    assert plans_list["items"][0]["plan_id"] == plan_id

    detail = client.get(f"/api/v1/events/{ev_id}/plans/{plan_id}").json()
    assert detail["plan"]["plan_id"] == plan_id
    assert len(detail["assignments"]) == 2
    assert detail["summary"]["assigned_guests"] == 2


def test_infeasible_plan_is_never_persisted_and_invalid_refs_return_422(
    client: TestClient,
) -> None:
    ev_id = client.post(
        "/api/v1/events",
        json={"name": "Tight Hall", "date": "2026-12-22", "venue_name": "Small Room"},
    ).json()["event_id"]

    t1 = client.put(
        f"/api/v1/events/{ev_id}/tables",
        json={"tables": [{"label": "T1", "capacity": 2, "is_wheelchair_accessible": False}]},
    ).json()[0]

    g1 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "WC Guest", "group_id": "Fam", "needs_wheelchair": True},
    ).json()

    # Invalid lock reference returns 422 API validation error
    bad_ref = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={
            "locked_assignments": [
                {"guest_id": str(uuid.uuid4()), "table_id": t1["table_id"]}
            ]
        },
    )
    assert bad_ref.status_code == 422

    # Infeasible wheelchair constraint returns 200 with infeasible status & persisted=False
    inf_resp = client.post(f"/api/v1/events/{ev_id}/optimize", json={})
    assert inf_resp.status_code == 200
    inf = inf_resp.json()
    assert inf["status"] == "infeasible"
    assert inf["persisted"] is False
    assert inf["plan"] is None
    assert any(d["code"] == "INSUFFICIENT_WHEELCHAIR_CAPACITY" for d in inf["diagnostics"])
    assert g1["guest_id"] not in {a["guest_id"] for a in inf["assignments"]}

    # Verify nothing was persisted
    assert client.get(f"/api/v1/events/{ev_id}/plans").json()["items"] == []


def test_400_guest_demo_optimization_and_independent_hard_constraint_audit(
    client: TestClient,
) -> None:
    seed = client.post("/api/v1/events/seed-demo").json()
    event_id = seed["event_id"]
    ws = client.get(f"/api/v1/events/{event_id}").json()

    opt_resp = client.post(
        f"/api/v1/events/{event_id}/optimize",
        json={"time_limit_sec": 5.0, "random_seed": 42, "num_search_workers": 4},
    )
    assert opt_resp.status_code == 200
    result = opt_resp.json()
    assert result["status"] in ("optimal", "feasible")
    assert result["persisted"] is True
    assert result["summary"]["total_confirmed_guests"] == 356
    assert result["summary"]["assigned_guests"] == 356
    assert result["summary"]["unassigned_guests"] == 0

    # Independently validate all 7 hard constraints against workspace entities
    from app.models.domain import Event, SeatAssignment

    event = Event(**ws["event"])
    tables = [VenueTable(**t) for t in ws["tables"]]
    guests = [Guest(**g) for g in ws["guests"]]
    conflicts = [GuestConflict(**c) for c in ws["conflicts"]]
    assignments = [SeatAssignment(**a) for a in result["assignments"]]

    violations = validate_solution(
        event=event,
        tables=tables,
        all_guests=guests,
        conflicts=conflicts,
        locked_assignments={},
        assignments=assignments,
    )
    assert violations == []

    # Verify incremental re-optimization preserves existing assignments when no change occurred
    inc_resp = client.post(
        f"/api/v1/events/{event_id}/optimize",
        json={
            "time_limit_sec": 3.0,
            "trigger": "late_rsvp",
            "num_search_workers": 4,
        },
    ).json()
    assert inc_resp["status"] in ("optimal", "feasible")
    assert inc_resp["summary"]["assigned_guests"] == 356
    assert (
        inc_resp["summary"]["objective_score"]
        == inc_resp["summary"]["recomputed_objective_score"]
    )


def test_previous_assignments_without_is_locked_remain_movable_and_resolve_conflicts(
    client: TestClient,
) -> None:
    ev_id = client.post(
        "/api/v1/events",
        json={"name": "Soft Prev Test", "date": "2026-12-23", "venue_name": "Hall"},
    ).json()["event_id"]

    tables = client.put(
        f"/api/v1/events/{ev_id}/tables",
        json={
            "tables": [
                {"label": "T1", "capacity": 3, "is_wheelchair_accessible": True},
                {"label": "T2", "capacity": 3, "is_wheelchair_accessible": True},
            ]
        },
    ).json()
    t1_id, t2_id = tables[0]["table_id"], tables[1]["table_id"]

    g1 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Rival 1", "group_id": "G1"},
    ).json()["guest_id"]
    g2 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Rival 2", "group_id": "G2"},
    ).json()["guest_id"]
    g3 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Friend 3", "group_id": "G3"},
    ).json()["guest_id"]

    client.post(
        f"/api/v1/events/{ev_id}/conflicts",
        json={"guest_a_id": g1, "guest_b_id": g2, "reason": "Must separate"},
    )

    # Omitting is_locked in previous_assignments must remain SOFT (movable), NOT locked
    res = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={
            "previous_assignments": [
                {"guest_id": g1, "table_id": t1_id},
                {"guest_id": g2, "table_id": t1_id},
            ],
            "locked_assignments": [{"guest_id": g3, "table_id": t2_id}],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "optimal"
    assert body["persisted"] is True
    by_guest = {a["guest_id"]: a for a in body["assignments"]}
    assert by_guest[g1["guest_id"] if isinstance(g1, dict) else g1]["table_id"] != by_guest[g2]["table_id"]
    assert by_guest[g3]["table_id"] == t2_id
    assert by_guest[g3]["is_locked"] is True
    assert body["summary"]["churn_count"] == 1


def test_invalid_rsvp_cannot_be_locked_and_failed_opt_preserves_active_plan(
    client: TestClient,
) -> None:
    ev_id = client.post(
        "/api/v1/events",
        json={"name": "Lock & Active Plan", "date": "2026-12-24", "venue_name": "Hall"},
    ).json()["event_id"]
    other_ev_id = client.post(
        "/api/v1/events",
        json={"name": "Other Event", "date": "2026-12-25", "venue_name": "Other Hall"},
    ).json()["event_id"]

    t1 = client.put(
        f"/api/v1/events/{ev_id}/tables",
        json={"tables": [{"label": "T1", "capacity": 2, "is_wheelchair_accessible": True}]},
    ).json()[0]

    g_conf = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Confirmed", "group_id": "Fam", "rsvp_status": "confirmed"},
    ).json()["guest_id"]
    g_pend = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Pending", "group_id": "Fam", "rsvp_status": "pending"},
    ).json()["guest_id"]
    g_late = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Late", "group_id": "Fam", "rsvp_status": "late_rsvp"},
    ).json()["guest_id"]
    g_decl = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Declined", "group_id": "Fam", "rsvp_status": "declined"},
    ).json()["guest_id"]

    # Non-confirmed guests cannot be locked -> 422 validation error
    for gid in (g_pend, g_late, g_decl):
        resp = client.post(
            f"/api/v1/events/{ev_id}/optimize",
            json={"locked_assignments": [{"guest_id": gid, "table_id": t1["table_id"]}]},
        )
        assert resp.status_code == 422

    # Create valid active plan
    ok = client.post(f"/api/v1/events/{ev_id}/optimize", json={}).json()
    assert ok["status"] == "optimal"
    active_plan_id = ok["plan"]["plan_id"]

    # Cross-event previous_plan_id rejected with 404
    cross = client.post(
        f"/api/v1/events/{other_ev_id}/optimize",
        json={"previous_plan_id": active_plan_id},
    )
    assert cross.status_code == 404

    # Make event infeasible (add 2 more confirmed guests => 3 > capacity 2)
    client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Extra 1", "group_id": "Fam"},
    )
    client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Extra 2", "group_id": "Fam"},
    )
    fail = client.post(f"/api/v1/events/{ev_id}/optimize", json={}).json()
    assert fail["status"] == "infeasible"
    assert fail["persisted"] is False

    # Active plan remains intact
    ws_after = client.get(f"/api/v1/events/{ev_id}").json()
    assert ws_after["event"]["active_plan_id"] == active_plan_id


def test_plan_pagination(client: TestClient) -> None:
    ev_id = client.post(
        "/api/v1/events",
        json={"name": "Plan Pagination", "date": "2026-12-26", "venue_name": "Hall"},
    ).json()["event_id"]
    client.put(
        f"/api/v1/events/{ev_id}/tables",
        json={"tables": [{"label": "T1", "capacity": 4}]},
    )
    client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Guest 1", "group_id": "Fam"},
    )

    plan_ids = []
    for _ in range(3):
        res = client.post(f"/api/v1/events/{ev_id}/optimize", json={}).json()
        plan_ids.append(res["plan"]["plan_id"])

    p1 = client.get(f"/api/v1/events/{ev_id}/plans?limit=2").json()
    assert len(p1["items"]) == 2
    assert p1["next_cursor"] is not None

    p2 = client.get(
        f"/api/v1/events/{ev_id}/plans?limit=2&cursor={p1['next_cursor']}"
    ).json()
    assert len(p2["items"]) == 1
    assert p2["next_cursor"] is None
    assert [p["plan_id"] for p in p1["items"] + p2["items"]] == plan_ids
