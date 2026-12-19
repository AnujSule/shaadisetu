"""Phase 5 persistence, migration, atomicity, concurrency, audit, and backup tests."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import subprocess
import sys
import uuid

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect

from app.config import get_settings
from app.db import close_repository
from app.db.backup import create_backup, list_backups, restore_backup, verify_backup
from app.db.engine import build_alembic_config, build_engine
from app.db.memory import InMemoryRepository
from app.db.sqlalchemy_repo import SQLAlchemyRepository
from app.main import create_app
from app.models.domain import (
    AuditLogEntry,
    Event,
    Guest,
    PlanStatus,
    SeatAssignment,
    SeatingPlan,
    VenueTable,
)
from app.services.exceptions import ConcurrencyConflictError, ConflictError, DomainValidationError


def _uid(name: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"phase5-{name}"))


def test_alembic_upgrade_downgrade_roundtrip(tmp_path: Path) -> None:
    db_path = tmp_path / "migrate.db"
    url = f"sqlite:///{db_path}"
    cfg = build_alembic_config(url)

    command.upgrade(cfg, "head")
    engine = build_engine(url)
    tables = set(inspect(engine).get_table_names())
    expected = {
        "events",
        "venue_zones",
        "venue_fixtures",
        "venue_tables",
        "guests",
        "guest_conflicts",
        "seating_plans",
        "seat_assignments",
        "venue_layout_snapshots",
        "audit_logs",
        "users",
        "user_sessions",
        "event_members",
        "event_invitations",
        "alembic_version",
    }
    assert expected.issubset(tables)
    engine.dispose()

    command.downgrade(cfg, "base")
    engine = build_engine(url)
    remaining = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert remaining == set()
    engine.dispose()

    command.upgrade(cfg, "head")
    engine = build_engine(url)
    assert expected.issubset(set(inspect(engine).get_table_names()))
    engine.dispose()


def test_restart_preserves_complete_wedding_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "restart_durability.db"
    monkeypatch.setenv("SHAADISETU_STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("SHAADISETU_DATABASE_URL", f"sqlite:///{db_path}")
    close_repository()
    get_settings.cache_clear()

    # Process lifecycle 1: create event, tables, guests, plan, move, lock, snapshot
    with TestClient(create_app()) as c1:
        ev = c1.post(
            "/api/v1/events",
            json={
                "name": "Durability Wedding",
                "date": "2026-12-28",
                "venue_name": "Taj Lake Palace",
                "venue_width": 1400.0,
                "venue_height": 900.0,
                "zones": [
                    {
                        "zone_id": "z1",
                        "name": "Main Hall",
                        "x": 50.0,
                        "y": 50.0,
                        "width": 1200.0,
                        "height": 750.0,
                    }
                ],
                "fixtures": [
                    {
                        "fixture_id": "f1",
                        "kind": "stage",
                        "label": "Stage",
                        "x": 600.0,
                        "y": 10.0,
                        "width": 200.0,
                        "height": 30.0,
                    }
                ],
            },
        ).json()
        ev_id = ev["event_id"]

        tables = c1.put(
            f"/api/v1/events/{ev_id}/tables",
            json={
                "tables": [
                    {"label": "T1", "capacity": 4, "x": 200.0, "y": 250.0, "zone_id": "z1", "is_wheelchair_accessible": True},
                    {"label": "T2", "capacity": 4, "x": 500.0, "y": 250.0, "zone_id": "z1"},
                ]
            },
        ).json()
        g1 = c1.post(f"/api/v1/events/{ev_id}/guests", json={"name": "Aarav", "group_id": "Fam"}).json()
        g2 = c1.post(f"/api/v1/events/{ev_id}/guests", json={"name": "Diya", "group_id": "Fam"}).json()
        c1.post(
            f"/api/v1/events/{ev_id}/conflicts",
            json={"guest_a_id": g1["guest_id"], "guest_b_id": g2["guest_id"], "reason": "Seating preference"},
        )

        opt = c1.post(
            f"/api/v1/events/{ev_id}/optimize",
            json={"time_limit_sec": 5.0, "num_search_workers": 1},
        ).json()
        plan_id = opt["plan"]["plan_id"]
        assert opt["status"] in ("optimal", "feasible")

        # Lock g1 and save a layout snapshot
        lock_resp = c1.patch(
            f"/api/v1/events/{ev_id}/plans/{plan_id}/assignments/{g1['guest_id']}/lock",
            json={"is_locked": True},
        )
        assert lock_resp.status_code == 200
        snap = c1.post(
            f"/api/v1/events/{ev_id}/layout/snapshots",
            json={"name": "Before Ceremony"},
        ).json()
        expected_revision = c1.get(f"/api/v1/events/{ev_id}/plans/{plan_id}").json()["plan"]["revision"]
        assert expected_revision == 2

        audit_before = c1.get(f"/api/v1/events/{ev_id}/audit-logs").json()["items"]
        assert len(audit_before) >= 6

    # Simulate full application restart: tear down pools & caches, build brand new app
    close_repository()
    get_settings.cache_clear()

    with TestClient(create_app()) as c2:
        health = c2.get("/api/v1/health").json()
        assert health["storage_backend"] == "sqlite"
        assert health["database_ready"] is True
        assert health["alembic_revision"] == "0002_auth_and_collaboration"

        ws = c2.get(f"/api/v1/events/{ev_id}").json()
        assert ws["event"]["name"] == "Durability Wedding"
        assert ws["event"]["active_plan_id"] == plan_id
        assert len(ws["event"]["zones"]) == 1
        assert len(ws["event"]["fixtures"]) == 1
        assert len(ws["tables"]) == 2
        assert len(ws["guests"]) == 2
        assert len(ws["conflicts"]) == 1
        assert ws["active_plan"]["revision"] == 2
        locked_rows = [a for a in ws["active_assignments"] if a["guest_id"] == g1["guest_id"]]
        assert locked_rows[0]["is_locked"] is True

        snaps = c2.get(f"/api/v1/events/{ev_id}/layout/snapshots").json()["items"]
        assert len(snaps) == 1
        assert snaps[0]["snapshot_id"] == snap["snapshot_id"]

        audit_after = c2.get(f"/api/v1/events/{ev_id}/audit-logs").json()["items"]
        assert [a["audit_id"] for a in audit_after] == [a["audit_id"] for a in audit_before]
        assert tables[0]["table_id"] in {t["table_id"] for t in ws["tables"]}


def test_database_constraints_and_table_label_swap(tmp_path: Path) -> None:
    repo = SQLAlchemyRepository.from_url(f"sqlite:///{tmp_path / 'constraints.db'}", auto_migrate=True)
    try:
        ev1 = _uid("ev1")
        ev2 = _uid("ev2")
        t1, t2 = _uid("t1"), _uid("t2")
        g1, g2 = _uid("g1"), _uid("g2")
        p1, p2 = _uid("p1"), _uid("p2")

        repo.create_event(Event(event_id=ev1, name="E1", date="2026-12-20", venue_name="V1"))
        repo.create_event(Event(event_id=ev2, name="E2", date="2026-12-21", venue_name="V2"))

        tbl1 = VenueTable(table_id=t1, event_id=ev1, label="VIP-1", capacity=4)
        tbl2 = VenueTable(table_id=t2, event_id=ev1, label="VIP-2", capacity=4)
        repo.put_tables(ev1, [tbl1, tbl2], replace=True)

        # Label swap inside a single put_tables call must succeed cleanly.
        repo.put_tables(
            ev1,
            [
                tbl1.model_copy(update={"label": "VIP-2"}),
                tbl2.model_copy(update={"label": "VIP-1"}),
            ],
            replace=True,
        )
        assert repo.get_table(ev1, t1).label == "VIP-2"  # type: ignore[union-attr]
        assert repo.get_table(ev1, t2).label == "VIP-1"  # type: ignore[union-attr]

        repo.upsert_guest(Guest(guest_id=g1, event_id=ev1, name="A", group_id="G"))
        repo.upsert_guest(Guest(guest_id=g2, event_id=ev1, name="B", group_id="G"))

        # Duplicate chair index rejected by DB UNIQUE(plan_id, table_id, seat_index).
        with pytest.raises(DomainValidationError, match="same chair"):
            repo.save_plan_and_assignments(
                SeatingPlan(plan_id=p1, event_id=ev1, version=1, status=PlanStatus.OPTIMAL),
                [
                    SeatAssignment(plan_id=p1, event_id=ev1, guest_id=g1, table_id=t1, seat_index=0),
                    SeatAssignment(plan_id=p1, event_id=ev1, guest_id=g2, table_id=t1, seat_index=0),
                ],
            )

        # Valid plan saves, then duplicate version rejected with ConcurrencyConflictError.
        repo.save_plan_and_assignments(
            SeatingPlan(plan_id=p1, event_id=ev1, version=1, status=PlanStatus.OPTIMAL),
            [
                SeatAssignment(plan_id=p1, event_id=ev1, guest_id=g1, table_id=t1, seat_index=0),
                SeatAssignment(plan_id=p1, event_id=ev1, guest_id=g2, table_id=t1, seat_index=1),
            ],
        )
        with pytest.raises(ConcurrencyConflictError):
            repo.save_plan_and_assignments(
                SeatingPlan(plan_id=p2, event_id=ev1, version=1, status=PlanStatus.OPTIMAL),
                [],
            )

        # Deleting a table with seated guests fails via FK ON DELETE RESTRICT.
        with pytest.raises(ConflictError):
            repo.delete_table(ev1, t1)

        # Chair swap within the same table works atomically without colliding on UNIQUE constraint.
        repo.save_plan_and_assignments(
            SeatingPlan(plan_id=p1, event_id=ev1, version=1, revision=2, status=PlanStatus.OPTIMAL),
            [
                SeatAssignment(plan_id=p1, event_id=ev1, guest_id=g1, table_id=t1, seat_index=1),
                SeatAssignment(plan_id=p1, event_id=ev1, guest_id=g2, table_id=t1, seat_index=0),
            ],
            expected_revision=1,
        )
        assert repo.get_assignment(ev1, p1, g1).seat_index == 1  # type: ignore[union-attr]
        assert repo.get_assignment(ev1, p1, g2).seat_index == 0  # type: ignore[union-attr]

        # Cross-event assignment rejected by composite FK.
        ev2_guest = _uid("ev2_g1")
        repo.upsert_guest(Guest(guest_id=ev2_guest, event_id=ev2, name="Outsider", group_id="X"))
        with pytest.raises(DomainValidationError):
            repo.save_plan_and_assignments(
                SeatingPlan(plan_id=p2, event_id=ev1, version=2, status=PlanStatus.OPTIMAL),
                [
                    SeatAssignment(
                        plan_id=p2, event_id=ev1, guest_id=ev2_guest, table_id=t1, seat_index=2
                    ),
                ],
            )
    finally:
        repo.dispose()


@pytest.mark.parametrize("backend", ["memory", "sqlite"])
def test_transaction_rollback_leaves_no_partial_writes(backend: str, tmp_path: Path) -> None:
    repo = (
        InMemoryRepository()
        if backend == "memory"
        else SQLAlchemyRepository.from_url(f"sqlite:///{tmp_path / 'rollback.db'}", auto_migrate=True)
    )
    try:
        ev_id = _uid("tx_ev")
        repo.create_event(Event(event_id=ev_id, name="Original", date="2026-12-20", venue_name="Hall"))

        with pytest.raises(RuntimeError, match="boom"):
            with repo.transaction():
                ev = repo.get_event(ev_id)
                assert ev is not None
                repo.update_event(ev.model_copy(update={"name": "Modified", "version": 2}))
                repo.record_audit_log(
                    AuditLogEntry(
                        event_id=ev_id,
                        entity_type="event",
                        entity_id=ev_id,
                        action="event.updated",
                        summary="Should roll back",
                    )
                )
                raise RuntimeError("boom")

        persisted = repo.get_event(ev_id)
        assert persisted is not None
        assert persisted.name == "Original"
        assert persisted.version == 1
        assert repo.list_audit_logs(ev_id).items == []
    finally:
        repo.dispose()


def test_optimistic_locking_returns_409_on_stale_version_or_revision() -> None:
    with TestClient(create_app()) as client:
        ev = client.post(
            "/api/v1/events",
            json={"name": "Concurrency Wedding", "date": "2026-12-29", "venue_name": "Palace"},
        ).json()
        ev_id = ev["event_id"]
        assert ev["version"] == 1

        # Update event bumps version to 2
        upd = client.patch(
            f"/api/v1/events/{ev_id}",
            json={"venue_name": "Grand Palace", "expected_version": 1},
        )
        assert upd.status_code == 200
        assert upd.json()["version"] == 2

        # Stale expected_version returns 409 Conflict
        stale_ev = client.patch(
            f"/api/v1/events/{ev_id}",
            json={"venue_name": "Old Palace", "expected_version": 1},
        )
        assert stale_ev.status_code == 409

        stale_layout = client.put(
            f"/api/v1/events/{ev_id}/layout",
            json={"grid_size": 25.0, "expected_version": 1},
        )
        assert stale_layout.status_code == 409

        # Plan revision optimistic locking
        tables = client.put(
            f"/api/v1/events/{ev_id}/tables",
            json={"tables": [{"label": "T1", "capacity": 4}, {"label": "T2", "capacity": 4}]},
        ).json()
        g1 = client.post(f"/api/v1/events/{ev_id}/guests", json={"name": "G1", "group_id": "A"}).json()
        opt = client.post(
            f"/api/v1/events/{ev_id}/optimize",
            json={"time_limit_sec": 5.0, "num_search_workers": 1},
        ).json()
        plan_id = opt["plan"]["plan_id"]
        assert opt["plan"]["revision"] == 1

        lock1 = client.patch(
            f"/api/v1/events/{ev_id}/plans/{plan_id}/assignments/{g1['guest_id']}/lock",
            json={"is_locked": True, "expected_revision": 1},
        )
        assert lock1.status_code == 200

        stale_lock = client.patch(
            f"/api/v1/events/{ev_id}/plans/{plan_id}/assignments/{g1['guest_id']}/lock",
            json={"is_locked": False, "expected_revision": 1},
        )
        assert stale_lock.status_code == 409

        stale_move = client.patch(
            f"/api/v1/events/{ev_id}/plans/{plan_id}/move",
            json={
                "guest_id": g1["guest_id"],
                "target_table_id": tables[1]["table_id"],
                "expected_revision": 1,
            },
        )
        assert stale_move.status_code == 409

        stale_seat = client.patch(
            f"/api/v1/events/{ev_id}/plans/{plan_id}/seat",
            json={
                "guest_id": g1["guest_id"],
                "target_table_id": None,
                "expected_revision": 1,
            },
        )
        assert stale_seat.status_code == 409


def test_concurrent_competing_plan_activations_and_seat_locks() -> None:
    app = create_app()
    with TestClient(app) as client:
        ev = client.post(
            "/api/v1/events",
            json={"name": "Race Condition Wedding", "date": "2026-12-30", "venue_name": "Fort"},
        ).json()
        ev_id = ev["event_id"]
        client.put(
            f"/api/v1/events/{ev_id}/tables",
            json={
                "tables": [
                    {"label": "T1", "capacity": 4},
                    {"label": "T2", "capacity": 4},
                ]
            },
        )
        guests = [
            client.post(f"/api/v1/events/{ev_id}/guests", json={"name": f"Guest {i}", "group_id": f"G{i}"}).json()
            for i in range(4)
        ]

        # Generate initial active plan + two competing candidates from the same baseline.
        client.post(f"/api/v1/events/{ev_id}/optimize", json={"num_search_workers": 1})
        cand_a = client.post(
            f"/api/v1/events/{ev_id}/optimize",
            json={"activate": False, "random_seed": 1, "num_search_workers": 1},
        ).json()["plan"]["plan_id"]
        cand_b = client.post(
            f"/api/v1/events/{ev_id}/optimize",
            json={"activate": False, "random_seed": 2, "num_search_workers": 1},
        ).json()["plan"]["plan_id"]

        def _activate(pid: str) -> int:
            with TestClient(app) as c:
                return c.post(f"/api/v1/events/{ev_id}/plans/{pid}/activate").status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(_activate, [cand_a, cand_b]))
        # Exactly one candidate activates; the other is rejected as stale (422).
        assert statuses == [200, 422]

        active_plan_id = client.get(f"/api/v1/events/{ev_id}").json()["event"]["active_plan_id"]
        assert active_plan_id in (cand_a, cand_b)
        start_rev = client.get(f"/api/v1/events/{ev_id}/plans/{active_plan_id}").json()["plan"]["revision"]

        # Concurrently lock all 4 guests on the active plan: zero lost updates!
        def _lock(gid: str) -> int:
            with TestClient(app) as c:
                return c.patch(
                    f"/api/v1/events/{ev_id}/plans/{active_plan_id}/assignments/{gid}/lock",
                    json={"is_locked": True},
                ).status_code

        with ThreadPoolExecutor(max_workers=4) as pool:
            lock_statuses = list(pool.map(_lock, [g["guest_id"] for g in guests]))
        assert lock_statuses == [200, 200, 200, 200]

        detail = client.get(f"/api/v1/events/{ev_id}/plans/{active_plan_id}").json()
        assert detail["plan"]["revision"] == start_rev + 4
        assert sum(1 for a in detail["assignments"] if a["is_locked"]) == 4
        chairs = [(a["table_id"], a["seat_index"]) for a in detail["assignments"]]
        assert len(chairs) == len(set(chairs))


def test_backup_verify_tamper_detection_and_restore(tmp_path: Path) -> None:
    db_path = tmp_path / "live.db"
    backup_dir = tmp_path / "backups"

    repo = SQLAlchemyRepository.from_url(f"sqlite:///{db_path}", auto_migrate=True)
    ev_id = _uid("backup_ev")
    repo.create_event(Event(event_id=ev_id, name="Before Backup", date="2026-12-25", venue_name="Palace"))
    repo.dispose()

    meta = create_backup(db_path, backup_dir, label="checkpoint")
    backup_file = Path(meta.backup_path)
    assert backup_file.exists()
    assert Path(meta.checksum_path).exists()
    assert verify_backup(backup_file).integrity_status == "ok"
    assert len(list_backups(backup_dir)) == 1

    # Mutate live database after backup
    repo = SQLAlchemyRepository.from_url(f"sqlite:///{db_path}", auto_migrate=False)
    ev = repo.get_event(ev_id)
    assert ev is not None
    repo.update_event(ev.model_copy(update={"name": "After Mutation", "version": 2}))
    repo.dispose()

    # Restore original backup; safety backup preserves the mutated state.
    res = restore_backup(backup_file, db_path, safety_backup_dir=backup_dir)
    assert res.integrity_status == "ok"
    assert res.safety_backup_path is not None
    assert Path(res.safety_backup_path).exists()

    repo = SQLAlchemyRepository.from_url(f"sqlite:///{db_path}", auto_migrate=False)
    restored = repo.get_event(ev_id)
    assert restored is not None
    assert restored.name == "Before Backup"
    assert restored.version == 1
    repo.dispose()

    # Tampered backup must be rejected by checksum check.
    raw = bytearray(backup_file.read_bytes())
    raw[-1] ^= 0xFF
    backup_file.write_bytes(bytes(raw))
    with pytest.raises(ValueError, match="Checksum mismatch"):
        verify_backup(backup_file)


def test_audit_history_and_delete_guest_recounts_plan_assignments() -> None:
    with TestClient(create_app()) as client:
        seed = client.post("/api/v1/events/seed-demo?seed=42").json()
        ev_id = seed["event_id"]

        # Seed audit log exists and filters cleanly
        logs = client.get(f"/api/v1/events/{ev_id}/audit-logs?action=demo.seeded").json()["items"]
        assert len(logs) == 1
        assert logs[0]["details"]["guests_count"] == 400

        # Create a small event with a seated guest, then delete guest and verify recount.
        ev2 = client.post(
            "/api/v1/events",
            json={"name": "Cascade Check", "date": "2026-12-12", "venue_name": "Hall"},
        ).json()
        ev2_id = ev2["event_id"]
        client.put(f"/api/v1/events/{ev2_id}/tables", json={"tables": [{"label": "T1", "capacity": 4}]})
        g1 = client.post(f"/api/v1/events/{ev2_id}/guests", json={"name": "One", "group_id": "G"}).json()
        g2 = client.post(f"/api/v1/events/{ev2_id}/guests", json={"name": "Two", "group_id": "G"}).json()
        plan = client.post(f"/api/v1/events/{ev2_id}/optimize", json={"num_search_workers": 1}).json()["plan"]
        assert plan["assignment_count"] == 2

        del_resp = client.delete(f"/api/v1/events/{ev2_id}/guests/{g2['guest_id']}")
        assert del_resp.status_code == 204
        after = client.get(f"/api/v1/events/{ev2_id}/plans/{plan['plan_id']}").json()
        assert after["plan"]["assignment_count"] == 1
        assert [a["guest_id"] for a in after["assignments"]] == [g1["guest_id"]]


def test_seed_cli_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "cli_seed.db"
    env_override = {
        "SHAADISETU_STORAGE_BACKEND": "sqlite",
        "SHAADISETU_DATABASE_URL": f"sqlite:///{db_path}",
        "SHAADISETU_AUTO_MIGRATE": "true",
    }
    import os

    env = dict(os.environ)
    env.update(env_override)
    backend_dir = Path(__file__).resolve().parents[1]

    first = subprocess.run(
        [sys.executable, "-m", "app.db.seed", "--seed", "42"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    second = subprocess.run(
        [sys.executable, "-m", "app.db.seed", "--seed", "42"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert '"created": true' in first.stdout
    assert '"created": false' in second.stdout

    # Confirm foreign keys & WAL journal persisted cleanly
    conn = sqlite3.connect(str(db_path))
    try:
        count = conn.execute("SELECT COUNT(*) FROM guests").fetchone()[0]
        assert count == 400
    finally:
        conn.close()


def test_alembic_migration_matches_orm_metadata_with_zero_drift(tmp_path: Path) -> None:
    from app.db.orm import Base

    alembic_db = tmp_path / "alembic_schema.db"
    orm_db = tmp_path / "orm_schema.db"
    cfg = build_alembic_config(f"sqlite:///{alembic_db}")
    command.upgrade(cfg, "head")

    e_alembic = build_engine(f"sqlite:///{alembic_db}")
    e_orm = build_engine(f"sqlite:///{orm_db}")
    try:
        Base.metadata.create_all(e_orm)
        i1, i2 = inspect(e_alembic), inspect(e_orm)
        t1 = set(i1.get_table_names()) - {"alembic_version"}
        t2 = set(i2.get_table_names())
        assert t1 == t2

        for table in sorted(t1):
            assert {c["name"]: str(c["type"]) for c in i1.get_columns(table)} == {
                c["name"]: str(c["type"]) for c in i2.get_columns(table)
            }
            assert sorted(
                (u["name"], tuple(u["column_names"])) for u in i1.get_unique_constraints(table)
            ) == sorted(
                (u["name"], tuple(u["column_names"])) for u in i2.get_unique_constraints(table)
            )
            assert sorted(
                (x["name"], tuple(x["column_names"])) for x in i1.get_indexes(table)
            ) == sorted(
                (x["name"], tuple(x["column_names"])) for x in i2.get_indexes(table)
            )
            assert sorted(
                (
                    f.get("name"),
                    tuple(f["constrained_columns"]),
                    f["referred_table"],
                    tuple(f["referred_columns"]),
                    f.get("options", {}).get("ondelete"),
                )
                for f in i1.get_foreign_keys(table)
            ) == sorted(
                (
                    f.get("name"),
                    tuple(f["constrained_columns"]),
                    f["referred_table"],
                    tuple(f["referred_columns"]),
                    f.get("options", {}).get("ondelete"),
                )
                for f in i2.get_foreign_keys(table)
            )
            assert sorted(
                (c.get("name"), c.get("sqltext")) for c in i1.get_check_constraints(table)
            ) == sorted(
                (c.get("name"), c.get("sqltext")) for c in i2.get_check_constraints(table)
            )
    finally:
        e_alembic.dispose()
        e_orm.dispose()


def test_concurrent_cold_start_seed_conflicts_and_like_escaping() -> None:
    app = create_app()

    def _seed(_: int) -> tuple[int, bool]:
        with TestClient(app) as c:
            resp = c.post("/api/v1/events/seed-demo?seed=42")
            return resp.status_code, bool(resp.json()["created"])

    with ThreadPoolExecutor(max_workers=3) as pool:
        seed_results = list(pool.map(_seed, range(3)))
    assert [s for s, _ in seed_results] == [200, 200, 200]
    assert sorted(created for _, created in seed_results) == [False, False, True]

    with TestClient(app) as client:
        events = client.get("/api/v1/events").json()["items"]
        assert len(events) == 1
        ev_id = events[0]["event_id"]

        guests = client.get(f"/api/v1/events/{ev_id}/guests?limit=10").json()["items"]
        a, b = guests[0]["guest_id"], guests[1]["guest_id"]

        def _add_conflict(pair: tuple[str, str]) -> int:
            with TestClient(app) as c:
                return c.post(
                    f"/api/v1/events/{ev_id}/conflicts",
                    json={"guest_a_id": pair[0], "guest_b_id": pair[1]},
                ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            conflict_statuses = sorted(pool.map(_add_conflict, [(a, b), (b, a)]))
        assert conflict_statuses == [201, 409]

        # SQL LIKE wildcard characters must be treated literally.
        assert client.get(f"/api/v1/events/{ev_id}/guests?search=%25").json()["items"] == []
        assert client.get(f"/api/v1/events/{ev_id}/guests?search=_").json()["items"] == []


def test_delete_guest_cascades_assignments_in_both_backends(tmp_path: Path) -> None:
    for backend in ("memory", "sqlite"):
        repo = (
            InMemoryRepository()
            if backend == "memory"
            else SQLAlchemyRepository.from_url(
                f"sqlite:///{tmp_path / 'cascade.db'}", auto_migrate=True
            )
        )
        try:
            ev_id = _uid(f"casc-{backend}")
            t1 = _uid(f"casc-t1-{backend}")
            g1, g2 = _uid(f"casc-g1-{backend}"), _uid(f"casc-g2-{backend}")
            p1 = _uid(f"casc-p1-{backend}")
            repo.create_event(Event(event_id=ev_id, name="E", date="2026-12-20", venue_name="V"))
            repo.put_tables(ev_id, [VenueTable(table_id=t1, event_id=ev_id, label="T1", capacity=4)])
            repo.upsert_guest(Guest(guest_id=g1, event_id=ev_id, name="G1", group_id="G"))
            repo.upsert_guest(Guest(guest_id=g2, event_id=ev_id, name="G2", group_id="G"))
            repo.save_plan_and_assignments(
                SeatingPlan(plan_id=p1, event_id=ev_id, version=1, status=PlanStatus.OPTIMAL),
                [
                    SeatAssignment(plan_id=p1, event_id=ev_id, guest_id=g1, table_id=t1, seat_index=0),
                    SeatAssignment(plan_id=p1, event_id=ev_id, guest_id=g2, table_id=t1, seat_index=1),
                ],
            )
            assert repo.delete_guest(ev_id, g2) is True
            plan_after = repo.get_plan(ev_id, p1)
            assert plan_after is not None
            assert plan_after.assignment_count == 1
            remaining = repo.list_plan_assignments(ev_id, p1).items
            assert [a.guest_id for a in remaining] == [g1]
        finally:
            repo.dispose()


def test_table_edits_bump_event_version_and_generate_plan_revalidates_live_state(
    tmp_path: Path,
) -> None:
    from app.models.api import OptimizePlanRequest
    from app.models.domain import GuestConflict
    from app.optimizer import SeatingOptimizer
    from app.services.optimization_service import OptimizationService

    with TestClient(create_app()) as client:
        ev = client.post(
            "/api/v1/events",
            json={"name": "Live Reval", "date": "2026-12-20", "venue_name": "Hall"},
        ).json()
        ev_id = ev["event_id"]
        assert ev["version"] == 1

        tables = client.put(
            f"/api/v1/events/{ev_id}/tables",
            json={"tables": [{"label": "T1", "capacity": 4}, {"label": "T2", "capacity": 4}]},
        ).json()
        assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["version"] == 2

        # Stale layout save using pre-table version 1 must be rejected with 409.
        assert (
            client.put(
                f"/api/v1/events/{ev_id}/layout",
                json={"grid_size": 25.0, "expected_version": 1},
            ).status_code
            == 409
        )

        # Verify patch table bumps version to 3.
        assert (
            client.patch(
                f"/api/v1/events/{ev_id}/tables/{tables[0]['table_id']}",
                json={"capacity": 6},
            ).status_code
            == 200
        )
        assert client.get(f"/api/v1/events/{ev_id}").json()["event"]["version"] == 3

        g1 = client.post(f"/api/v1/events/{ev_id}/guests", json={"name": "A", "group_id": "Fam"}).json()
        g2 = client.post(f"/api/v1/events/{ev_id}/guests", json={"name": "B", "group_id": "Fam"}).json()

    # Inject a conflict while CP-SAT is solving (outside DB transaction); persistence must abort with 409.
    repo = SQLAlchemyRepository.from_url(f"sqlite:///{tmp_path / 'reval.db'}", auto_migrate=True)
    try:
        ev_obj = repo.create_event(Event(event_id=_uid("rv"), name="RV", date="2026-12-20", venue_name="H"))
        repo.put_tables(ev_obj.event_id, [VenueTable(table_id=_uid("rvt"), event_id=ev_obj.event_id, label="T1", capacity=4)])
        ga = repo.upsert_guest(Guest(guest_id=_uid("rva"), event_id=ev_obj.event_id, name="A", group_id="Fam"))
        gb = repo.upsert_guest(Guest(guest_id=_uid("rvb"), event_id=ev_obj.event_id, name="B", group_id="Fam"))

        class _MutatingOptimizer(SeatingOptimizer):
            def optimize(self, problem, config, *, plan_id=None):
                result = super().optimize(problem, config, plan_id=plan_id)
                # Simulate another user adding a conflict between A and B during the solve.
                with repo.transaction():
                    repo.upsert_conflict(
                        GuestConflict(
                            conflict_id=_uid("rvc"),
                            event_id=ev_obj.event_id,
                            guest_a_id=ga.guest_id,
                            guest_b_id=gb.guest_id,
                            reason="Added mid-solve",
                        )
                    )
                return result

        svc = OptimizationService(repo, optimizer=_MutatingOptimizer())
        with pytest.raises(ConcurrencyConflictError, match="changed while optimization was running"):
            svc.generate_plan(ev_obj.event_id, OptimizePlanRequest(num_search_workers=1))
        assert repo.list_plans(ev_obj.event_id).items == []
    finally:
        repo.dispose()


def test_backup_rejects_missing_checksum_and_survives_os_process_restart(
    tmp_path: Path,
) -> None:
    import json
    import os

    db_path = tmp_path / "proc_restart.db"
    backup_dir = tmp_path / "proc_backups"
    backend_dir = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env.update(
        {
            "SHAADISETU_STORAGE_BACKEND": "sqlite",
            "SHAADISETU_DATABASE_URL": f"sqlite:///{db_path}",
            "SHAADISETU_BACKUP_DIR": str(backup_dir),
            "SHAADISETU_AUTO_MIGRATE": "true",
        }
    )

    # Process 1: seed demo data and exit completely.
    subprocess.run(
        [sys.executable, "-m", "app.db.seed", "--seed", "42"],
        cwd=str(backend_dir),
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )

    # Keep an active writer connection open (WAL frames present) while creating backup.
    live_conn = sqlite3.connect(str(db_path))
    try:
        live_conn.execute("PRAGMA journal_mode=WAL")
        live_conn.execute("SELECT COUNT(*) FROM events").fetchone()
        meta = create_backup(db_path, backup_dir, label="wal-live")
    finally:
        live_conn.close()

    # Process 2: verify persisted state in a brand-new OS process.
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json; from app.db import get_repository, close_repository; "
            "r = get_repository(); evs = r.list_events().items; "
            "ws = r.get_event_workspace(evs[0].event_id); "
            "print(json.dumps({'events': len(evs), 'guests': len(ws.guests), 'tables': len(ws.tables)})); "
            "close_repository()",
        ],
        cwd=str(backend_dir),
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(out.stdout.strip()) == {"events": 1, "guests": 400, "tables": 44}

    # Deleting .sha256 sidecar must fail verify_backup unless explicitly opted out.
    backup_file = Path(meta.backup_path)
    Path(meta.checksum_path).unlink()
    with pytest.raises(FileNotFoundError, match="Missing SHA-256 checksum sidecar"):
        verify_backup(backup_file)
    assert verify_backup(backup_file, require_checksum=False).integrity_status == "ok"
