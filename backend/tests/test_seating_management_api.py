"""Tests for candidate activation, manual reassignment, persistent locks, and plan comparison."""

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


def _create_event_with_tables(client: TestClient) -> tuple[str, list[dict]]:
    ev = client.post(
        "/api/v1/events",
        json={"name": "Aarti & Kabir Wedding", "date": "2026-12-27", "venue_name": "Palace"},
    ).json()
    ev_id = ev["event_id"]
    tables = client.put(
        f"/api/v1/events/{ev_id}/tables",
        json={
            "tables": [
                {"label": "T1", "capacity": 2, "is_wheelchair_accessible": True},
                {"label": "T2", "capacity": 2, "is_wheelchair_accessible": False},
                {"label": "T3", "capacity": 3, "is_wheelchair_accessible": True},
            ]
        },
    ).json()
    return ev_id, tables


def test_candidate_plan_persistence_and_explicit_activation_including_stale_and_cross_event(
    client: TestClient,
) -> None:
    ev_id, _tables = _create_event_with_tables(client)
    other_ev_id, _ = _create_event_with_tables(client)

    client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Guest 1", "group_id": "Fam"},
    )

    # Plan 1 activated by default
    p1 = client.post(f"/api/v1/events/{ev_id}/optimize", json={}).json()
    p1_id = p1["plan"]["plan_id"]
    assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"] == p1_id

    # Candidate Plan 2 with activate=False must NOT overwrite active_plan_id
    p2 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"activate": False},
    ).json()
    assert p2["persisted"] is True
    p2_id = p2["plan"]["plan_id"]
    assert p2_id != p1_id
    assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"] == p1_id

    # Cross-event activation rejected cleanly (404), leaving p1_id intact
    assert (
        client.post(f"/api/v1/events/{other_ev_id}/plans/{p2_id}/activate").status_code
        == 404
    )
    assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"] == p1_id

    # Make p2 stale by adding a new confirmed guest -> activation rejected (422)
    g2 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "New Confirmed Guest", "group_id": "Fam"},
    ).json()
    stale_act = client.post(f"/api/v1/events/{ev_id}/plans/{p2_id}/activate")
    assert stale_act.status_code == 422
    assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"] == p1_id

    # Decline the new guest again, then activate p2 cleanly
    client.patch(
        f"/api/v1/events/{ev_id}/guests/{g2['guest_id']}",
        json={"rsvp_status": "declined"},
    )
    ok_act = client.post(f"/api/v1/events/{ev_id}/plans/{p2_id}/activate")
    assert ok_act.status_code == 200
    assert ok_act.json()["event"]["active_plan_id"] == p2_id


def test_manual_move_enforces_capacity_wheelchair_conflicts_locks_and_atomicity(
    client: TestClient,
) -> None:
    ev_id, tables = _create_event_with_tables(client)
    t1_id, t2_id, t3_id = tables[0]["table_id"], tables[1]["table_id"], tables[2]["table_id"]

    g_wc = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Dadi Wheelchair", "group_id": "A", "needs_wheelchair": True},
    ).json()["guest_id"]
    g_rival1 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Rival 1", "group_id": "B"},
    ).json()["guest_id"]
    g_rival2 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Rival 2", "group_id": "C"},
    ).json()["guest_id"]
    g_extra = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Extra Guest", "group_id": "D"},
    ).json()["guest_id"]

    client.post(
        f"/api/v1/events/{ev_id}/conflicts",
        json={"guest_a_id": g_rival1, "guest_b_id": g_rival2, "reason": "Feud"},
    )

    # Lock initial seating: T1=[g_wc, g_rival1] (cap=2 FULL), T2=[g_rival2], T3=[g_extra]
    opt = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={
            "locked_assignments": [
                {"guest_id": g_wc, "table_id": t1_id},
                {"guest_id": g_rival1, "table_id": t1_id},
                {"guest_id": g_rival2, "table_id": t2_id},
                {"guest_id": g_extra, "table_id": t3_id},
            ]
        },
    ).json()
    plan_id = opt["plan"]["plan_id"]

    # 1. Moving locked guest rejected with 409
    locked_move = client.patch(
        f"/api/v1/events/{ev_id}/plans/{plan_id}/move",
        json={"guest_id": g_wc, "target_table_id": t3_id},
    )
    assert locked_move.status_code == 409

    # Unlock g_wc, g_rival2, g_extra
    for gid in (g_wc, g_rival2, g_extra):
        u = client.patch(
            f"/api/v1/events/{ev_id}/plans/{plan_id}/assignments/{gid}/lock",
            json={"is_locked": False},
        )
        assert u.status_code == 200
        assert u.json()["is_locked"] is False

    # 2. Wheelchair guest cannot move to non-accessible T2 (422)
    wc_fail = client.patch(
        f"/api/v1/events/{ev_id}/plans/{plan_id}/move",
        json={"guest_id": g_wc, "target_table_id": t2_id},
    )
    assert wc_fail.status_code == 422

    # 3. Conflict violation: g_rival2 cannot move to T1 where g_rival1 sits (422)
    # First move g_wc to T3 so T1 has open capacity (1/2)
    ok_wc_move = client.patch(
        f"/api/v1/events/{ev_id}/plans/{plan_id}/move",
        json={"guest_id": g_wc, "target_table_id": t3_id},
    )
    assert ok_wc_move.status_code == 200
    moved_wc = next(a for a in ok_wc_move.json()["assignments"] if a["guest_id"] == g_wc)
    assert moved_wc["is_manual"] is True
    assert moved_wc["is_locked"] is False  # is_manual kept separate from is_locked!
    assert moved_wc["changed_from_table_id"] == t1_id
    assert any("Manually reassigned" in r for r in moved_wc["reasons"])

    conflict_fail = client.patch(
        f"/api/v1/events/{ev_id}/plans/{plan_id}/move",
        json={"guest_id": g_rival2, "target_table_id": t1_id},
    )
    assert conflict_fail.status_code == 422

    # 4. Capacity exceeded: move g_extra to T2 (1/2 -> 2/2 FULL), then fail moving another guest to T2
    assert (
        client.patch(
            f"/api/v1/events/{ev_id}/plans/{plan_id}/move",
            json={"guest_id": g_extra, "target_table_id": t2_id},
        ).status_code
        == 200
    )
    # Unlock g_rival1 and try moving to full T2 -> 422, leaving g_rival1 at T1
    client.patch(
        f"/api/v1/events/{ev_id}/plans/{plan_id}/assignments/{g_rival1}/lock",
        json={"is_locked": False},
    )
    cap_fail = client.patch(
        f"/api/v1/events/{ev_id}/plans/{plan_id}/move",
        json={"guest_id": g_rival1, "target_table_id": t2_id},
    )
    assert cap_fail.status_code == 422
    detail_after = client.get(f"/api/v1/events/{ev_id}/plans/{plan_id}").json()
    rival1_assign = next(a for a in detail_after["assignments"] if a["guest_id"] == g_rival1)
    assert rival1_assign["table_id"] == t1_id

    # 5. Cross-event move/lock returns 404
    other_ev_id, _ = _create_event_with_tables(client)
    assert (
        client.patch(
            f"/api/v1/events/{other_ev_id}/plans/{plan_id}/move",
            json={"guest_id": g_rival1, "target_table_id": t3_id},
        ).status_code
        == 404
    )


def test_persistent_lock_respected_and_unlock_respected_by_subsequent_optimizer(
    client: TestClient,
) -> None:
    ev_id, tables = _create_event_with_tables(client)
    t1_id, t3_id = tables[0]["table_id"], tables[2]["table_id"]

    # Family of 3 + 1 outsider
    fam = [
        client.post(
            f"/api/v1/events/{ev_id}/guests",
            json={"name": f"Fam {i}", "group_id": "Sharma"},
        ).json()["guest_id"]
        for i in range(3)
    ]

    # Put Fam[0] on T1 (cap=2) and Fam[1], Fam[2] on T3 (cap=3) via initial lock, then optimize
    p1 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"locked_assignments": [{"guest_id": fam[0], "table_id": t1_id}]},
    ).json()
    p1_id = p1["plan"]["plan_id"]

    # Verify persistent lock on active plan forces subsequent optimizer (trigger=initial!) to keep Fam[0] at T1
    p2 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"trigger": "initial", "activate": False},
    ).json()
    fam0_p2 = next(a for a in p2["assignments"] if a["guest_id"] == fam[0])
    assert fam0_p2["table_id"] == t1_id
    assert fam0_p2["is_locked"] is True

    # Now unlock Fam[0] on active p1_id, and re-optimize -> solver unites all 3 Sharma members at T3!
    client.patch(
        f"/api/v1/events/{ev_id}/plans/{p1_id}/assignments/{fam[0]}/lock",
        json={"is_locked": False},
    )
    p3 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={
            "trigger": "initial",
            "weights": {
                "group_split_weight": 200,
                "occupancy_imbalance_weight": 0,
                "side_cohesion_weight": 0,
            },
        },
    ).json()
    assert {a["table_id"] for a in p3["assignments"]} == {t3_id}


def test_plan_comparison_tracks_changed_unchanged_newly_assigned_and_removed_guests(
    client: TestClient,
) -> None:
    ev_id, tables = _create_event_with_tables(client)
    t1_id, t2_id = tables[0]["table_id"], tables[1]["table_id"]

    g_stay = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Stay Guest", "group_id": "G1", "rsvp_status": "confirmed"},
    ).json()["guest_id"]
    g_drop = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Drop Guest", "group_id": "G2", "rsvp_status": "confirmed"},
    ).json()["guest_id"]
    g_late = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Late Guest", "group_id": "G1", "rsvp_status": "late_rsvp"},
    ).json()["guest_id"]

    # Plan 1 (active): g_stay + g_drop
    p1 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={
            "locked_assignments": [
                {"guest_id": g_stay, "table_id": t1_id},
                {"guest_id": g_drop, "table_id": t2_id},
            ]
        },
    ).json()
    p1_id = p1["plan"]["plan_id"]

    # Decline g_drop, confirm g_late, and unlock g_stay so we can move g_stay to t2
    client.patch(
        f"/api/v1/events/{ev_id}/guests/{g_drop}",
        json={"rsvp_status": "declined"},
    )
    client.patch(
        f"/api/v1/events/{ev_id}/guests/{g_late}",
        json={"rsvp_status": "confirmed"},
    )

    # Candidate Plan 2 (not activated): seat g_stay and g_late on T2
    p2 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={
            "activate": False,
            "previous_plan_id": p1_id,
            "trigger": "late_rsvp",
            "locked_assignments": [
                {"guest_id": g_stay, "table_id": t2_id},
                {"guest_id": g_late, "table_id": t2_id},
            ],
        },
    ).json()
    p2_id = p2["plan"]["plan_id"]

    cmp_resp = client.get(
        f"/api/v1/events/{ev_id}/plans/{p2_id}/compare?baseline_plan_id={p1_id}"
    )
    assert cmp_resp.status_code == 200
    diff = cmp_resp.json()
    assert diff["baseline_plan_id"] == p1_id
    assert diff["candidate_plan_id"] == p2_id
    assert diff["changed_count"] == 1
    assert diff["changed_guests"][0]["guest_id"] == g_stay
    assert diff["unchanged_count"] == 0
    assert diff["newly_assigned_count"] == 1
    assert diff["newly_assigned_guests"][0]["guest_id"] == g_late
    assert diff["removed_or_unconfirmed_count"] == 1
    assert diff["removed_or_unconfirmed_guests"][0]["guest_id"] == g_drop
    assert diff["unassigned_confirmed_count"] == 0
    assert len(diff["table_occupancy_deltas"]) == 3
    t1_delta = next(d for d in diff["table_occupancy_deltas"] if d["table_id"] == t1_id)
    assert t1_delta["baseline_count"] == 1 and t1_delta["candidate_count"] == 0 and t1_delta["delta"] == -1


def test_multiple_candidates_plan_isolation_and_stale_activation_after_active_lock_change(
    client: TestClient,
) -> None:
    ev_id, tables = _create_event_with_tables(client)
    t1_id, t2_id, t3_id = tables[0]["table_id"], tables[1]["table_id"], tables[2]["table_id"]

    g1 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Guest 1", "group_id": "G1"},
    ).json()["guest_id"]
    g2 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Guest 2", "group_id": "G2"},
    ).json()["guest_id"]

    # Active plan v1: g1 @ T1, g2 @ T2 (unlocked)
    p1 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={
            "previous_assignments": [
                {"guest_id": g1, "table_id": t1_id},
                {"guest_id": g2, "table_id": t2_id},
            ]
        },
    ).json()
    p1_id = p1["plan"]["plan_id"]

    # Generate multiple candidates v2 and v3 without modifying active plan
    p2 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={
            "activate": False,
            "locked_assignments": [{"guest_id": g1, "table_id": t3_id}],
        },
    ).json()
    p3 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"activate": False},
    ).json()
    p2_id = p2["plan"]["plan_id"]
    p3_id = p3["plan"]["plan_id"]

    assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"] == p1_id

    # Snapshot p1 and p3 assignments before mutating p2
    p1_before = client.get(f"/api/v1/events/{ev_id}/plans/{p1_id}").json()["assignments"]
    p3_before = client.get(f"/api/v1/events/{ev_id}/plans/{p3_id}").json()["assignments"]

    # Modify p2 (move g2 to T3) -> p1 and p3 remain untouched
    moved_p2 = client.patch(
        f"/api/v1/events/{ev_id}/plans/{p2_id}/move",
        json={"guest_id": g2, "target_table_id": t3_id},
    )
    assert moved_p2.status_code == 200
    assert client.get(f"/api/v1/events/{ev_id}/plans/{p1_id}").json()["assignments"] == p1_before
    assert client.get(f"/api/v1/events/{ev_id}/plans/{p3_id}").json()["assignments"] == p3_before

    # Now lock g1 on active plan p1 AFTER p2 was created -> p2 (which puts g1 at T3) becomes stale!
    p1_g1_table = next(a["table_id"] for a in p1_before if a["guest_id"] == g1)
    if p1_g1_table == t3_id:
        # Move g1 on p1 to T1 first so it differs from p2's T3
        client.patch(
            f"/api/v1/events/{ev_id}/plans/{p1_id}/move",
            json={"guest_id": g1, "target_table_id": t1_id},
        )
    lock_resp = client.patch(
        f"/api/v1/events/{ev_id}/plans/{p1_id}/assignments/{g1}/lock",
        json={"is_locked": True},
    )
    assert lock_resp.status_code == 200

    stale_act = client.post(f"/api/v1/events/{ev_id}/plans/{p2_id}/activate")
    assert stale_act.status_code == 422
    assert "stale" in stale_act.json()["detail"].lower()
    assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"] == p1_id


def test_comparison_separates_unassigned_confirmed_from_removed_unconfirmed_guests(
    client: TestClient,
) -> None:
    ev_id, tables = _create_event_with_tables(client)
    t1_id = tables[0]["table_id"]

    g_stay = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Stay", "group_id": "G1", "rsvp_status": "confirmed"},
    ).json()["guest_id"]
    g_declined = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Decliner", "group_id": "G1", "rsvp_status": "confirmed"},
    ).json()["guest_id"]

    # Plan 1 seats g_stay (locked at t1_id) and g_declined
    p1_id = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"locked_assignments": [{"guest_id": g_stay, "table_id": t1_id}]},
    ).json()["plan"]["plan_id"]

    # Generate Plan 2 while g_declined is declined -> Plan 2 keeps g_stay at t1_id via churn/lock
    client.patch(
        f"/api/v1/events/{ev_id}/guests/{g_declined}",
        json={"rsvp_status": "declined"},
    )
    p2_id = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"activate": False, "previous_plan_id": p1_id, "trigger": "late_rsvp"},
    ).json()["plan"]["plan_id"]

    # Now add a newly confirmed guest AFTER p2 was created (so p2 is missing g_new_conf)
    g_new_conf = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Newly Confirmed", "group_id": "G2", "rsvp_status": "confirmed"},
    ).json()["guest_id"]

    diff = client.get(
        f"/api/v1/events/{ev_id}/plans/{p2_id}/compare?baseline_plan_id={p1_id}"
    ).json()
    assert diff["unchanged_count"] == 1
    assert [g["guest_id"] for g in diff["removed_or_unconfirmed_guests"]] == [g_declined]
    assert [g["guest_id"] for g in diff["unassigned_confirmed_guests"]] == [g_new_conf]
    assert sum(d["delta"] for d in diff["table_occupancy_deltas"]) == -1


def test_stale_candidate_rejected_after_manual_move_on_active_plan(
    client: TestClient,
) -> None:
    ev_id, tables = _create_event_with_tables(client)
    t1_id, t2_id = tables[0]["table_id"], tables[1]["table_id"]

    g1 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Movable Guest", "group_id": "G1"},
    ).json()["guest_id"]

    p1 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"previous_assignments": [{"guest_id": g1, "table_id": t1_id}]},
    ).json()
    p1_id = p1["plan"]["plan_id"]
    assert p1["plan"]["revision"] == 1

    cand = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"activate": False},
    ).json()
    cand_id = cand["plan"]["plan_id"]
    assert cand["plan"]["baseline_plan_id"] == p1_id
    assert cand["plan"]["baseline_revision"] == 1

    p1_table = next(a["table_id"] for a in p1["assignments"] if a["guest_id"] == g1)
    other_table = t2_id if p1_table != t2_id else t1_id
    move_resp = client.patch(
        f"/api/v1/events/{ev_id}/plans/{p1_id}/move",
        json={"guest_id": g1, "target_table_id": other_table},
    )
    assert move_resp.status_code == 200
    assert move_resp.json()["plan"]["revision"] == 2

    stale = client.post(f"/api/v1/events/{ev_id}/plans/{cand_id}/activate")
    assert stale.status_code == 422
    assert "stale" in stale.json()["detail"].lower()
    assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"] == p1_id


def test_stale_candidate_rejected_after_lock_and_unlock_on_active_plan(
    client: TestClient,
) -> None:
    ev_id, tables = _create_event_with_tables(client)
    t1_id = tables[0]["table_id"]

    g1 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Lock Toggle Guest", "group_id": "G1"},
    ).json()["guest_id"]

    # Active plan starts with g1 locked to t1_id
    p1 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"locked_assignments": [{"guest_id": g1, "table_id": t1_id}]},
    ).json()
    p1_id = p1["plan"]["plan_id"]

    # Candidate C1 generated at active revision 1
    c1 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"activate": False},
    ).json()
    c1_id = c1["plan"]["plan_id"]
    assert c1["plan"]["baseline_plan_id"] == p1_id
    assert c1["plan"]["baseline_revision"] == 1

    # Unlock g1 on active plan P1 -> revision becomes 2 -> C1 is now stale
    unlock_resp = client.patch(
        f"/api/v1/events/{ev_id}/plans/{p1_id}/assignments/{g1}/lock",
        json={"is_locked": False},
    )
    assert unlock_resp.status_code == 200
    p1_after_unlock = client.get(f"/api/v1/events/{ev_id}/plans/{p1_id}").json()["plan"]
    assert p1_after_unlock["revision"] == 2

    stale_after_unlock = client.post(f"/api/v1/events/{ev_id}/plans/{c1_id}/activate")
    assert stale_after_unlock.status_code == 422
    assert "stale" in stale_after_unlock.json()["detail"].lower()
    assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"] == p1_id

    # Generate Candidate C2 at active revision 2, then lock g1 again -> revision becomes 3 -> C2 is stale
    c2 = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"activate": False},
    ).json()
    c2_id = c2["plan"]["plan_id"]
    assert c2["plan"]["baseline_revision"] == 2

    lock_resp = client.patch(
        f"/api/v1/events/{ev_id}/plans/{p1_id}/assignments/{g1}/lock",
        json={"is_locked": True},
    )
    assert lock_resp.status_code == 200
    assert (
        client.get(f"/api/v1/events/{ev_id}/plans/{p1_id}").json()["plan"]["revision"] == 3
    )

    stale_after_lock = client.post(f"/api/v1/events/{ev_id}/plans/{c2_id}/activate")
    assert stale_after_lock.status_code == 422
    assert "stale" in stale_after_lock.json()["detail"].lower()
    assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"] == p1_id


def test_stale_candidate_rejected_when_another_candidate_was_activated_first(
    client: TestClient,
) -> None:
    ev_id, _tables = _create_event_with_tables(client)
    client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Solo Guest", "group_id": "G1"},
    )

    # Case 1: Both candidates generated before any active plan exists (baseline_plan_id=None)
    c1 = client.post(f"/api/v1/events/{ev_id}/optimize", json={"activate": False}).json()
    c2 = client.post(f"/api/v1/events/{ev_id}/optimize", json={"activate": False}).json()
    c1_id = c1["plan"]["plan_id"]
    c2_id = c2["plan"]["plan_id"]
    assert c1["plan"]["baseline_plan_id"] is None
    assert c1["plan"]["baseline_revision"] is None

    act_c2 = client.post(f"/api/v1/events/{ev_id}/plans/{c2_id}/activate")
    assert act_c2.status_code == 200
    assert act_c2.json()["event"]["active_plan_id"] == c2_id

    stale_c1 = client.post(f"/api/v1/events/{ev_id}/plans/{c1_id}/activate")
    assert stale_c1.status_code == 422
    assert "stale" in stale_c1.json()["detail"].lower()
    assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"] == c2_id

    # Case 2: Both c3 and c4 generated against active plan c2, then c4 is activated first
    c3 = client.post(f"/api/v1/events/{ev_id}/optimize", json={"activate": False}).json()
    c4 = client.post(f"/api/v1/events/{ev_id}/optimize", json={"activate": False}).json()
    c3_id = c3["plan"]["plan_id"]
    c4_id = c4["plan"]["plan_id"]
    assert c3["plan"]["baseline_plan_id"] == c2_id
    assert c4["plan"]["baseline_plan_id"] == c2_id

    assert client.post(f"/api/v1/events/{ev_id}/plans/{c4_id}/activate").status_code == 200
    stale_c3 = client.post(f"/api/v1/events/{ev_id}/plans/{c3_id}/activate")
    assert stale_c3.status_code == 422
    assert "stale" in stale_c3.json()["detail"].lower()
    assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"] == c4_id


def test_candidate_activation_succeeds_when_baseline_remains_unchanged(
    client: TestClient,
) -> None:
    ev_id, tables = _create_event_with_tables(client)
    t1_id, t2_id = tables[0]["table_id"], tables[1]["table_id"]

    g1 = client.post(
        f"/api/v1/events/{ev_id}/guests",
        json={"name": "Steady Guest", "group_id": "G1"},
    ).json()["guest_id"]

    p1 = client.post(f"/api/v1/events/{ev_id}/optimize", json={}).json()
    p1_id = p1["plan"]["plan_id"]

    cand = client.post(
        f"/api/v1/events/{ev_id}/optimize",
        json={"activate": False},
    ).json()
    cand_id = cand["plan"]["plan_id"]
    assert cand["plan"]["baseline_plan_id"] == p1_id
    assert cand["plan"]["baseline_revision"] == p1["plan"]["revision"]

    # Modifying the candidate itself (without modifying baseline P1) keeps baseline unchanged
    cand_table = next(a["table_id"] for a in cand["assignments"] if a["guest_id"] == g1)
    other_table = t2_id if cand_table != t2_id else t1_id
    assert (
        client.patch(
            f"/api/v1/events/{ev_id}/plans/{cand_id}/move",
            json={"guest_id": g1, "target_table_id": other_table},
        ).status_code
        == 200
    )

    ok = client.post(f"/api/v1/events/{ev_id}/plans/{cand_id}/activate")
    assert ok.status_code == 200
    assert ok.json()["event"]["active_plan_id"] == cand_id
