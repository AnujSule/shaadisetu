"""Phase 6 tests: auth, sessions, RBAC, invitations, ownership, audit attribution, and WebSockets."""

from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.config import get_settings
from app.db import close_repository, get_repository
from app.main import create_app
from app.services.security import hash_password, verify_password


@pytest.fixture()
def auth_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    db_path = tmp_path / "phase6_auth.db"
    monkeypatch.setenv("SHAADISETU_STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("SHAADISETU_DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("SHAADISETU_AUTO_MIGRATE", "true")
    monkeypatch.setenv("SHAADISETU_AUTH_ENABLED", "true")
    close_repository()
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as tc:
        yield tc
    close_repository()
    get_settings.cache_clear()


def _register(client: TestClient, email: str, name: str, password: str = "StrongPass123!") -> dict:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "display_name": name, "password": password},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_password_hashing_uses_salted_scrypt_and_constant_time_verify() -> None:
    h1 = hash_password("WeddingPass!42")
    h2 = hash_password("WeddingPass!42")
    assert h1.startswith("scrypt$16384$8$1$")
    assert h1 != h2  # Random salt per hash
    assert verify_password("WeddingPass!42", h1) is True
    assert verify_password("WrongPassword", h1) is False
    assert verify_password("WeddingPass!42", "corrupted-hash") is False


def test_register_login_me_logout_and_duplicate_email_rejection(auth_app: TestClient) -> None:
    # Unauthenticated access to protected endpoints must return 401.
    assert auth_app.get("/api/v1/events").status_code == 401
    assert auth_app.get("/api/v1/auth/me").status_code == 401

    # Short password rejected.
    assert (
        auth_app.post(
            "/api/v1/auth/register",
            json={"email": "short@example.com", "display_name": "Short", "password": "123"},
        ).status_code
        == 422
    )

    reg = _register(auth_app, "Ananya@Example.com", "Ananya Sharma")
    token = reg["token"]
    assert "password_hash" not in reg["user"]

    # Case-insensitive duplicate email returns 409.
    dup = auth_app.post(
        "/api/v1/auth/register",
        json={
            "email": "ananya@example.com",
            "display_name": "Duplicate",
            "password": "AnotherPassword1!",
        },
    )
    assert dup.status_code == 409

    # Bearer token works.
    me = auth_app.get("/api/v1/auth/me", headers=_auth(token))
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "Ananya@Example.com"

    # Wrong password returns 401.
    bad_login = auth_app.post(
        "/api/v1/auth/login",
        json={"email": "ananya@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Logout revokes the token server-side immediately.
    logout_resp = auth_app.post("/api/v1/auth/logout", headers=_auth(token))
    assert logout_resp.status_code == 204
    assert auth_app.get("/api/v1/auth/me", headers=_auth(token)).status_code == 401

    # Fresh login succeeds and works via HttpOnly cookie.
    login_resp = auth_app.post(
        "/api/v1/auth/login",
        json={"email": "ananya@example.com", "password": "StrongPass123!"},
    )
    assert login_resp.status_code == 200
    assert "shaadisetu_session" in login_resp.cookies
    assert auth_app.get("/api/v1/auth/me").status_code == 200


def test_cross_event_isolation_and_per_user_demo_seed(auth_app: TestClient) -> None:
    owner_a = _register(auth_app, "owner.a@example.com", "Owner A")
    owner_b = _register(auth_app, "owner.b@example.com", "Owner B")

    ev_a = auth_app.post(
        "/api/v1/events",
        headers=_auth(owner_a["token"]),
        json={"name": "A's Wedding", "date": "2026-12-20", "venue_name": "Hall A"},
    ).json()
    ev_a_id = ev_a["event_id"]

    # Add a guest & table on A's event.
    auth_app.put(
        f"/api/v1/events/{ev_a_id}/tables",
        headers=_auth(owner_a["token"]),
        json={"tables": [{"label": "T1", "capacity": 4}]},
    )
    auth_app.post(
        f"/api/v1/events/{ev_a_id}/guests",
        headers=_auth(owner_a["token"]),
        json={"name": "Secret Guest", "group_id": "Family"},
    )
    auth_app.post(
        f"/api/v1/events/{ev_a_id}/optimize",
        headers=_auth(owner_a["token"]),
        json={"num_search_workers": 1},
    )

    # B cannot see A's event in list or access guests/plans/layout/audit directly.
    b_events = auth_app.get("/api/v1/events", headers=_auth(owner_b["token"])).json()
    assert b_events["items"] == []
    for path in (
        f"/api/v1/events/{ev_a_id}",
        f"/api/v1/events/{ev_a_id}/guests",
        f"/api/v1/events/{ev_a_id}/tables",
        f"/api/v1/events/{ev_a_id}/layout",
        f"/api/v1/events/{ev_a_id}/plans",
        f"/api/v1/events/{ev_a_id}/audit-logs",
        f"/api/v1/events/{ev_a_id}/members",
    ):
        assert auth_app.get(path, headers=_auth(owner_b["token"])).status_code == 403

    # Each user seeding demo wedding receives their OWN isolated 400-guest event.
    demo_a = auth_app.post("/api/v1/events/seed-demo?seed=42", headers=_auth(owner_a["token"])).json()
    demo_b = auth_app.post("/api/v1/events/seed-demo?seed=42", headers=_auth(owner_b["token"])).json()
    assert demo_a["created"] is True
    assert demo_b["created"] is True
    assert demo_a["event_id"] != demo_b["event_id"]
    assert auth_app.get(f"/api/v1/events/{demo_a['event_id']}", headers=_auth(owner_b["token"])).status_code == 403


def test_full_rbac_matrix_invitations_audit_attribution_and_ownership_transfer(
    auth_app: TestClient,
) -> None:
    owner = _register(auth_app, "owner@example.com", "Priya Owner")
    admin = _register(auth_app, "admin@example.com", "Rohan Admin")
    planner = _register(auth_app, "planner@example.com", "Meera Planner")
    viewer = _register(auth_app, "viewer@example.com", "Karan Viewer")
    intruder = _register(auth_app, "intruder@example.com", "Eve Intruder")

    ev = auth_app.post(
        "/api/v1/events",
        headers=_auth(owner["token"]),
        json={"name": "Royal Wedding", "date": "2026-12-22", "venue_name": "Palace"},
    ).json()
    ev_id = ev["event_id"]

    # Owner invites admin, planner, and viewer.
    inv_admin = auth_app.post(
        f"/api/v1/events/{ev_id}/invitations",
        headers=_auth(owner["token"]),
        json={"email": "admin@example.com", "role": "admin"},
    )
    assert inv_admin.status_code == 201
    inv_planner = auth_app.post(
        f"/api/v1/events/{ev_id}/invitations",
        headers=_auth(owner["token"]),
        json={"email": "planner@example.com", "role": "planner"},
    )
    assert inv_planner.status_code == 201
    inv_viewer = auth_app.post(
        f"/api/v1/events/{ev_id}/invitations",
        headers=_auth(owner["token"]),
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    assert inv_viewer.status_code == 201

    # Intruder cannot accept planner's invitation token (email mismatch -> 403).
    hijack = auth_app.post(
        "/api/v1/auth/invitations/accept",
        headers=_auth(intruder["token"]),
        json={"token": inv_planner.json()["invite_token"]},
    )
    assert hijack.status_code == 403

    # Each invited user sees their pending invitation in /auth/me and accepts it.
    assert len(auth_app.get("/api/v1/auth/me", headers=_auth(planner["token"])).json()["pending_invitations"]) == 1
    assert (
        auth_app.post(
            "/api/v1/auth/invitations/accept",
            headers=_auth(admin["token"]),
            json={"token": inv_admin.json()["invite_token"]},
        ).status_code
        == 200
    )
    assert (
        auth_app.post(
            "/api/v1/auth/invitations/accept",
            headers=_auth(planner["token"]),
            json={"token": inv_planner.json()["invite_token"]},
        ).status_code
        == 200
    )
    assert (
        auth_app.post(
            "/api/v1/auth/invitations/accept",
            headers=_auth(viewer["token"]),
            json={"token": inv_viewer.json()["invite_token"]},
        ).status_code
        == 200
    )

    # Re-accepting an already-used token fails (422).
    assert (
        auth_app.post(
            "/api/v1/auth/invitations/accept",
            headers=_auth(viewer["token"]),
            json={"token": inv_viewer.json()["invite_token"]},
        ).status_code
        == 422
    )

    # Verify workspace reports caller's role.
    assert auth_app.get(f"/api/v1/events/{ev_id}", headers=_auth(viewer["token"])).json()["my_role"] == "viewer"
    assert auth_app.get(f"/api/v1/events/{ev_id}", headers=_auth(planner["token"])).json()["my_role"] == "planner"

    # Viewer can read, but cannot mutate anything.
    assert auth_app.get(f"/api/v1/events/{ev_id}/guests", headers=_auth(viewer["token"])).status_code == 200
    assert (
        auth_app.post(
            f"/api/v1/events/{ev_id}/guests",
            headers=_auth(viewer["token"]),
            json={"name": "Blocked Guest", "group_id": "G"},
        ).status_code
        == 403
    )
    assert (
        auth_app.put(
            f"/api/v1/events/{ev_id}/layout",
            headers=_auth(viewer["token"]),
            json={"grid_size": 25.0},
        ).status_code
        == 403
    )
    assert (
        auth_app.post(
            f"/api/v1/events/{ev_id}/optimize",
            headers=_auth(viewer["token"]),
            json={},
        ).status_code
        == 403
    )
    assert (
        auth_app.get(
            f"/api/v1/events/{ev_id}/invitations",
            headers=_auth(viewer["token"]),
        ).status_code
        == 403
    )

    # Planner can edit tables, guests, layout, and run optimizer — but NOT update event metadata or invite members.
    tables = auth_app.put(
        f"/api/v1/events/{ev_id}/tables",
        headers=_auth(planner["token"]),
        json={"tables": [{"label": "T1", "capacity": 4}, {"label": "T2", "capacity": 4}]},
    )
    assert tables.status_code == 200
    guest = auth_app.post(
        f"/api/v1/events/{ev_id}/guests",
        headers=_auth(planner["token"]),
        json={"name": "Dadi Ji", "group_id": "Elders"},
    )
    assert guest.status_code == 201
    opt = auth_app.post(
        f"/api/v1/events/{ev_id}/optimize",
        headers=_auth(planner["token"]),
        json={"num_search_workers": 1},
    )
    assert opt.status_code == 200
    plan_id = opt.json()["plan"]["plan_id"]
    plan_rev = opt.json()["plan"]["revision"]

    assert (
        auth_app.patch(
            f"/api/v1/events/{ev_id}",
            headers=_auth(planner["token"]),
            json={"name": "Renamed By Planner"},
        ).status_code
        == 403
    )
    assert (
        auth_app.post(
            f"/api/v1/events/{ev_id}/invitations",
            headers=_auth(planner["token"]),
            json={"email": "new@example.com", "role": "viewer"},
        ).status_code
        == 403
    )

    # Admin can update event metadata and invite planners/viewers, but NOT admins or transfer ownership.
    assert (
        auth_app.patch(
            f"/api/v1/events/{ev_id}",
            headers=_auth(admin["token"]),
            json={"venue_name": "Updated Palace"},
        ).status_code
        == 200
    )
    assert (
        auth_app.post(
            f"/api/v1/events/{ev_id}/invitations",
            headers=_auth(admin["token"]),
            json={"email": "other.admin@example.com", "role": "admin"},
        ).status_code
        == 403
    )
    assert (
        auth_app.post(
            f"/api/v1/events/{ev_id}/transfer-ownership",
            headers=_auth(admin["token"]),
            json={"new_owner_user_id": planner["user"]["user_id"]},
        ).status_code
        == 403
    )

    # Simultaneous organizer edit conflict: planner & admin both load plan_rev; planner edits first, admin gets 409.
    target_table = tables.json()[1]["table_id"]
    current_table = opt.json()["assignments"][0]["table_id"]
    alt_table = target_table if current_table != target_table else tables.json()[0]["table_id"]
    move_ok = auth_app.patch(
        f"/api/v1/events/{ev_id}/plans/{plan_id}/move",
        headers=_auth(planner["token"]),
        json={
            "guest_id": guest.json()["guest_id"],
            "target_table_id": alt_table,
            "expected_revision": plan_rev,
        },
    )
    assert move_ok.status_code == 200

    move_conflict = auth_app.patch(
        f"/api/v1/events/{ev_id}/plans/{plan_id}/move",
        headers=_auth(admin["token"]),
        json={
            "guest_id": guest.json()["guest_id"],
            "target_table_id": current_table,
            "expected_revision": plan_rev,
        },
    )
    assert move_conflict.status_code == 409

    # Audit log attributes every mutation to the exact authenticated organizer.
    audit_items = auth_app.get(
        f"/api/v1/events/{ev_id}/audit-logs", headers=_auth(owner["token"])
    ).json()["items"]
    move_entry = next(a for a in audit_items if a["action"] == "assignment.moved")
    assert "Meera Planner" in move_entry["actor"]
    assert move_entry["actor_user_id"] == planner["user"]["user_id"]

    # Revoking a pending invitation prevents acceptance.
    pending_rev = auth_app.post(
        f"/api/v1/events/{ev_id}/invitations",
        headers=_auth(admin["token"]),
        json={"email": "revoked@example.com", "role": "viewer"},
    ).json()
    revoked_user = _register(auth_app, "revoked@example.com", "Revoked User")
    assert (
        auth_app.delete(
            f"/api/v1/events/{ev_id}/invitations/{pending_rev['invitation']['invitation_id']}",
            headers=_auth(admin["token"]),
        ).status_code
        == 200
    )
    assert (
        auth_app.post(
            "/api/v1/auth/invitations/accept",
            headers=_auth(revoked_user["token"]),
            json={"token": pending_rev["invite_token"]},
        ).status_code
        == 422
    )

    # Expired invitation is rejected.
    exp_inv = auth_app.post(
        f"/api/v1/events/{ev_id}/invitations",
        headers=_auth(admin["token"]),
        json={"email": "expired@example.com", "role": "viewer"},
    ).json()
    exp_user = _register(auth_app, "expired@example.com", "Expired User")
    repo = get_repository()
    with repo.transaction():
        from sqlalchemy import update
        from app.db.orm import EventInvitationRow

        session = repo._active_session()  # type: ignore[attr-defined]
        session.execute(
            update(EventInvitationRow)
            .where(EventInvitationRow.invitation_id == exp_inv["invitation"]["invitation_id"])
            .values(expires_at=datetime.now(timezone.utc) - timedelta(hours=1))
        )
    assert (
        auth_app.post(
            "/api/v1/auth/invitations/accept",
            headers=_auth(exp_user["token"]),
            json={"token": exp_inv["invite_token"]},
        ).status_code
        == 422
    )

    # Ownership transfer promotes admin -> owner and demotes previous owner -> admin.
    xfer = auth_app.post(
        f"/api/v1/events/{ev_id}/transfer-ownership",
        headers=_auth(owner["token"]),
        json={"new_owner_user_id": admin["user"]["user_id"]},
    )
    assert xfer.status_code == 200
    assert xfer.json()["owner_user_id"] == admin["user"]["user_id"]
    members = {
        m["user_id"]: m["role"]
        for m in auth_app.get(
            f"/api/v1/events/{ev_id}/members", headers=_auth(admin["token"])
        ).json()["items"]
    }
    assert members[admin["user"]["user_id"]] == "owner"
    assert members[owner["user"]["user_id"]] == "admin"

    # Removing a collaborator revokes their access immediately.
    assert (
        auth_app.delete(
            f"/api/v1/events/{ev_id}/members/{viewer['user']['user_id']}",
            headers=_auth(admin["token"]),
        ).status_code
        == 204
    )
    assert (
        auth_app.get(f"/api/v1/events/{ev_id}", headers=_auth(viewer["token"])).status_code
        == 403
    )


def test_realtime_websocket_collaboration_auth_and_broadcast(auth_app: TestClient) -> None:
    owner = _register(auth_app, "ws.owner@example.com", "WS Owner")
    outsider = _register(auth_app, "ws.outsider@example.com", "WS Outsider")

    ev = auth_app.post(
        "/api/v1/events",
        headers=_auth(owner["token"]),
        json={"name": "Live WS Wedding", "date": "2026-12-23", "venue_name": "Hall"},
    ).json()
    ev_id = ev["event_id"]

    # Unauthorized & non-member WebSocket connections are rejected.
    with pytest.raises(Exception):
        with auth_app.websocket_connect(f"/api/v1/events/{ev_id}/ws"):
            pass
    with pytest.raises(Exception):
        with auth_app.websocket_connect(
            f"/api/v1/events/{ev_id}/ws?token={outsider['token']}"
        ):
            pass

    # Authenticated member receives live JSON notification after a committed mutation.
    with auth_app.websocket_connect(
        f"/api/v1/events/{ev_id}/ws?token={owner['token']}"
    ) as ws:
        resp = auth_app.post(
            f"/api/v1/events/{ev_id}/guests",
            headers=_auth(owner["token"]),
            json={"name": "Live Guest", "group_id": "VIP"},
        )
        assert resp.status_code == 201
        msg = ws.receive_json()
        assert msg["type"] == "guest.updated"
        assert msg["event_id"] == ev_id
        assert "WS Owner" in msg["actor"]


def test_csrf_cswsh_input_bounds_expired_status_and_concurrent_invites(
    auth_app: TestClient,
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    # Oversized email/name rejected cleanly with 422 (no DB overflow 500).
    assert (
        auth_app.post(
            "/api/v1/auth/register",
            json={
                "email": ("a" * 250) + "@example.com",
                "display_name": "Long",
                "password": "StrongPassword1!",
            },
        ).status_code
        == 422
    )
    assert (
        auth_app.post(
            "/api/v1/auth/register",
            json={
                "email": "valid@example.com",
                "display_name": "x" * 121,
                "password": "StrongPassword1!",
            },
        ).status_code
        == 422
    )

    owner = _register(auth_app, "csrf.owner@example.com", "CSRF Owner")
    # Cookie-authenticated state-changing request from disallowed Origin -> 403.
    blocked = auth_app.post(
        "/api/v1/events",
        headers={"Origin": "https://evil.example"},
        json={"name": "Evil Event", "date": "2026-12-20", "venue_name": "Bad"},
    )
    assert blocked.status_code == 403

    # Allowed origin succeeds.
    ev_resp = auth_app.post(
        "/api/v1/events",
        headers={"Origin": "http://127.0.0.1:5173"},
        json={"name": "Safe Event", "date": "2026-12-20", "venue_name": "Palace"},
    )
    assert ev_resp.status_code == 201
    ev_id = ev_resp.json()["event_id"]

    # Cross-origin cookie-auth WebSocket handshake rejected (CSWSH guard).
    with pytest.raises(Exception):
        with auth_app.websocket_connect(
            f"/api/v1/events/{ev_id}/ws",
            headers={"origin": "https://evil.example"},
        ):
            pass

    # Concurrent duplicate invitations for the same email serialize cleanly -> [201, 409].
    def _invite(_: int) -> int:
        with TestClient(auth_app.app) as c:
            return c.post(
                f"/api/v1/events/{ev_id}/invitations",
                headers=_auth(owner["token"]),
                json={"email": "race@example.com", "role": "planner"},
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        inv_statuses = sorted(pool.map(_invite, range(2)))
    assert inv_statuses == [201, 409]

    # Expired invitation commits status='expired' (not rolled back!).
    invs = auth_app.get(
        f"/api/v1/events/{ev_id}/invitations", headers=_auth(owner["token"])
    ).json()["items"]
    race_inv_id = invs[0]["invitation_id"]
    fresh_inv = auth_app.post(
        f"/api/v1/events/{ev_id}/invitations",
        headers=_auth(owner["token"]),
        json={"email": "exp.persist@example.com", "role": "viewer"},
    ).json()
    exp_user = _register(auth_app, "exp.persist@example.com", "Exp Persist")
    repo = get_repository()
    with repo.transaction():
        from sqlalchemy import update
        from app.db.orm import EventInvitationRow

        session = repo._active_session()  # type: ignore[attr-defined]
        session.execute(
            update(EventInvitationRow)
            .where(EventInvitationRow.invitation_id == fresh_inv["invitation"]["invitation_id"])
            .values(expires_at=datetime.now(timezone.utc) - timedelta(hours=2))
        )
    assert (
        auth_app.post(
            "/api/v1/auth/invitations/accept",
            headers=_auth(exp_user["token"]),
            json={"token": fresh_inv["invite_token"]},
        ).status_code
        == 422
    )
    persisted_inv = repo.get_invitation(ev_id, fresh_inv["invitation"]["invitation_id"])
    assert persisted_inv is not None
    assert persisted_inv.status.value == "expired"
    assert race_inv_id is not None


def test_removed_member_live_websocket_is_disconnected(auth_app: TestClient) -> None:
    from starlette.websockets import WebSocketDisconnect

    owner = _register(auth_app, "kick.owner@example.com", "Kick Owner")
    viewer = _register(auth_app, "kick.viewer@example.com", "Kick Viewer")
    ev = auth_app.post(
        "/api/v1/events",
        headers=_auth(owner["token"]),
        json={"name": "Kick Test", "date": "2026-12-20", "venue_name": "Hall"},
    ).json()
    ev_id = ev["event_id"]
    inv = auth_app.post(
        f"/api/v1/events/{ev_id}/invitations",
        headers=_auth(owner["token"]),
        json={"email": "kick.viewer@example.com", "role": "viewer"},
    ).json()
    assert (
        auth_app.post(
            "/api/v1/auth/invitations/accept",
            headers=_auth(viewer["token"]),
            json={"token": inv["invite_token"]},
        ).status_code
        == 200
    )

    with auth_app.websocket_connect(
        f"/api/v1/events/{ev_id}/ws?token={viewer['token']}"
    ) as ws:
        rm = auth_app.delete(
            f"/api/v1/events/{ev_id}/members/{viewer['user']['user_id']}",
            headers=_auth(owner["token"]),
        )
        assert rm.status_code == 204
        with pytest.raises(WebSocketDisconnect) as exc_info:
            ws.receive_text()
        assert exc_info.value.code == 4403
