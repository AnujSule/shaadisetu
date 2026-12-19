"""Tests for the Phase 4 chair-level drag-and-drop seat assignment endpoint."""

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


def _bootstrap(client: TestClient) -> dict:
    """Two 4-seat tables (one accessible) and six confirmed guests in two groups."""
    event_id = client.post(
        "/api/v1/events",
        json={
            "name": "Chair Drag Wedding",
            "date": "2026-10-10",
            "venue_name": "Courtyard",
            "venue_width": 1000.0,
            "venue_height": 800.0,
        },
    ).json()["event_id"]

    tables = client.put(
        f"/api/v1/events/{event_id}/tables",
        json={
            "replace": True,
            "tables": [
                {
                    "label": "A",
                    "capacity": 4,
                    "x": 200.0,
                    "y": 300.0,
                    "is_wheelchair_accessible": True,
                },
                {"label": "B", "capacity": 4, "x": 600.0, "y": 300.0},
            ],
        },
    ).json()
    table_by_label = {t["label"]: t["table_id"] for t in tables}

    guests: dict[str, str] = {}
    people = [
        ("Aarav", "Sharma", False),
        ("Bhavna", "Sharma", False),
        ("Chirag", "Sharma", False),
        ("Divya", "Mehta", False),
        ("Esha", "Mehta", False),
        ("Farid", "Mehta", True),
    ]
    for name, group, wheelchair in people:
        guests[name] = client.post(
            f"/api/v1/events/{event_id}/guests",
            json={
                "name": name,
                "group_id": group,
                "rsvp_status": "confirmed",
                "needs_wheelchair": wheelchair,
            },
        ).json()["guest_id"]

    plan = client.post(
        f"/api/v1/events/{event_id}/optimize",
        json={"time_limit_sec": 10.0, "random_seed": 11, "num_search_workers": 1},
    ).json()
    assert plan["status"] in ("optimal", "feasible")

    return {
        "event_id": event_id,
        "tables": table_by_label,
        "guests": guests,
        "plan_id": plan["plan"]["plan_id"],
    }


def _seat(client: TestClient, ctx: dict, **body) -> object:
    return client.patch(
        f"/api/v1/events/{ctx['event_id']}/plans/{ctx['plan_id']}/seat", json=body
    )


def _assignments(client: TestClient, ctx: dict) -> dict[str, dict]:
    detail = client.get(
        f"/api/v1/events/{ctx['event_id']}/plans/{ctx['plan_id']}"
    ).json()
    return {a["guest_id"]: a for a in detail["assignments"]}


def test_unseat_then_reseat_a_guest_into_a_specific_chair(client: TestClient) -> None:
    ctx = _bootstrap(client)
    aarav = ctx["guests"]["Aarav"]
    before = _assignments(client, ctx)[aarav]

    unseat = _seat(client, ctx, guest_id=aarav, target_table_id=None)
    assert unseat.status_code == 200
    body = unseat.json()
    assert aarav not in {a["guest_id"] for a in body["assignments"]}
    assert body["summary"]["unassigned_guests"] == 1
    assert body["summary"]["assigned_guests"] == 5
    assert body["plan"]["revision"] == 2

    # An incomplete plan cannot be activated.
    activate = client.post(
        f"/api/v1/events/{ctx['event_id']}/plans/{ctx['plan_id']}/activate"
    )
    assert activate.status_code == 422
    assert "no assignment" in activate.json()["detail"]

    # Drop the guest back onto an explicit free chair.
    free_table = before["table_id"]
    taken = {
        a["seat_index"]
        for a in _assignments(client, ctx).values()
        if a["table_id"] == free_table
    }
    target_seat = next(i for i in range(4) if i not in taken)

    reseat = _seat(
        client,
        ctx,
        guest_id=aarav,
        target_table_id=free_table,
        target_seat_index=target_seat,
    )
    assert reseat.status_code == 200
    placed = {a["guest_id"]: a for a in reseat.json()["assignments"]}[aarav]
    assert placed["table_id"] == free_table
    assert placed["seat_index"] == target_seat
    assert placed["is_manual"] is True
    assert reseat.json()["summary"]["unassigned_guests"] == 0


def test_dropping_a_guest_on_an_occupied_chair_swaps_them(client: TestClient) -> None:
    ctx = _bootstrap(client)
    seats = _assignments(client, ctx)
    table_a = ctx["tables"]["A"]
    table_b = ctx["tables"]["B"]

    farid = ctx["guests"]["Farid"]
    # The wheelchair user may not move to inaccessible table B, so never pick him.
    mover = min(g for g, a in seats.items() if a["table_id"] == table_a and g != farid)
    occupant = min(g for g, a in seats.items() if a["table_id"] == table_b)
    mover_seat = seats[mover]["seat_index"]
    occupant_seat = seats[occupant]["seat_index"]

    resp = _seat(
        client,
        ctx,
        guest_id=mover,
        target_table_id=table_b,
        target_seat_index=occupant_seat,
    )
    assert resp.status_code == 200
    after = {a["guest_id"]: a for a in resp.json()["assignments"]}

    assert after[mover]["table_id"] == table_b
    assert after[mover]["seat_index"] == occupant_seat
    assert after[occupant]["table_id"] == table_a
    assert after[occupant]["seat_index"] == mover_seat
    assert after[mover]["is_manual"] and after[occupant]["is_manual"]
    assert resp.json()["summary"]["assigned_guests"] == 6

    # on_occupied="reject" refuses instead of swapping.
    rejected = _seat(
        client,
        ctx,
        guest_id=occupant,
        target_table_id=table_b,
        target_seat_index=occupant_seat,
        on_occupied="reject",
    )
    assert rejected.status_code == 409
    assert "already taken" in rejected.json()["detail"]


def test_chair_level_rules_are_enforced_server_side(client: TestClient) -> None:
    ctx = _bootstrap(client)
    event_id = ctx["event_id"]
    plan_id = ctx["plan_id"]
    table_a = ctx["tables"]["A"]
    table_b = ctx["tables"]["B"]
    farid = ctx["guests"]["Farid"]

    # Wheelchair users may only be dropped onto accessible tables.
    seats = _assignments(client, ctx)
    assert seats[farid]["table_id"] == table_a
    blocked = _seat(client, ctx, guest_id=farid, target_table_id=table_b)
    assert blocked.status_code == 422
    assert "wheelchair" in blocked.json()["detail"].lower()

    # A chair index beyond the table's capacity does not exist.
    bad_chair = _seat(
        client, ctx, guest_id=farid, target_table_id=table_a, target_seat_index=9
    )
    assert bad_chair.status_code == 422
    assert "does not exist" in bad_chair.json()["detail"]

    # Locked guests cannot be dragged at all.
    lock = client.patch(
        f"/api/v1/events/{event_id}/plans/{plan_id}/assignments/{farid}/lock",
        json={"is_locked": True},
    )
    assert lock.status_code == 200
    locked_move = _seat(client, ctx, guest_id=farid, target_table_id=table_a,
                        target_seat_index=0)
    assert locked_move.status_code == 409
    assert "locked" in locked_move.json()["detail"].lower()

    # Neither can another guest be swapped into a locked chair.
    locked_seat = _assignments(client, ctx)[farid]["seat_index"]
    other = next(
        g
        for g, a in _assignments(client, ctx).items()
        if a["table_id"] == table_b
    )
    swap_into_lock = _seat(
        client,
        ctx,
        guest_id=other,
        target_table_id=table_a,
        target_seat_index=locked_seat,
    )
    assert swap_into_lock.status_code == 409
    assert "unlock" in swap_into_lock.json()["detail"].lower()

    # Unchanged on disk after every rejection.
    assert _assignments(client, ctx)[farid]["table_id"] == table_a


def test_conflicting_guests_cannot_be_dropped_at_the_same_table(
    client: TestClient,
) -> None:
    ctx = _bootstrap(client)
    event_id = ctx["event_id"]
    table_a = ctx["tables"]["A"]
    table_b = ctx["tables"]["B"]
    seats = _assignments(client, ctx)

    farid = ctx["guests"]["Farid"]
    # Exclude the wheelchair user so the wheelchair rule cannot mask the conflict rule.
    at_a = sorted(g for g, a in seats.items() if a["table_id"] == table_a and g != farid)
    at_b = sorted(g for g, a in seats.items() if a["table_id"] == table_b)
    assert at_a and at_b

    conflict = client.post(
        f"/api/v1/events/{event_id}/conflicts",
        json={"guest_a_id": at_a[0], "guest_b_id": at_b[0], "reason": "Old feud"},
    )
    assert conflict.status_code == 201

    free_seat = next(
        i for i in range(4) if i not in {seats[g]["seat_index"] for g in at_b}
    )
    resp = _seat(
        client,
        ctx,
        guest_id=at_a[0],
        target_table_id=table_b,
        target_seat_index=free_seat,
    )
    assert resp.status_code == 422
    assert "Conflict violation" in resp.json()["detail"]
    assert "Old feud" in resp.json()["detail"]
    assert _assignments(client, ctx)[at_a[0]]["table_id"] == table_a


def test_table_capacity_is_enforced_for_chair_drops(client: TestClient) -> None:
    ctx = _bootstrap(client)
    table_a = ctx["tables"]["A"]
    table_b = ctx["tables"]["B"]

    # Fill table A to capacity by moving everyone there until it refuses.
    at_b = [g for g, a in _assignments(client, ctx).items() if a["table_id"] == table_b]
    results = [
        _seat(client, ctx, guest_id=g, target_table_id=table_a).status_code
        for g in at_b
    ]
    assert 422 in results, "table A should refuse the guest that would be its fifth"
    seats = _assignments(client, ctx)
    assert sum(1 for a in seats.values() if a["table_id"] == table_a) == 4


def test_explicit_chair_choices_survive_later_edits(client: TestClient) -> None:
    ctx = _bootstrap(client)
    table_a = ctx["tables"]["A"]
    seats = _assignments(client, ctx)
    at_a = sorted(g for g, a in seats.items() if a["table_id"] == table_a)
    assert len(at_a) >= 2

    first, second = at_a[0], at_a[1]
    first_seat = seats[first]["seat_index"]
    second_seat = seats[second]["seat_index"]

    swap = _seat(
        client, ctx, guest_id=first, target_table_id=table_a,
        target_seat_index=second_seat,
    )
    assert swap.status_code == 200

    after = _assignments(client, ctx)
    assert after[first]["seat_index"] == second_seat
    assert after[second]["seat_index"] == first_seat

    # A subsequent, unrelated chair edit must not reshuffle the pinned chairs.
    other = next(g for g, a in after.items() if a["table_id"] != table_a)
    taken = {a["seat_index"] for a in after.values() if a["table_id"] == table_a}
    free = next(i for i in range(4) if i not in taken)
    moved = _seat(
        client, ctx, guest_id=other, target_table_id=table_a, target_seat_index=free
    )
    assert moved.status_code == 200

    final = {a["guest_id"]: a for a in moved.json()["assignments"]}
    assert final[first]["seat_index"] == second_seat
    assert final[second]["seat_index"] == first_seat
    assert final[other]["seat_index"] == free
