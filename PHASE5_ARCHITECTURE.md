# ShaadiSetu — Phase 5 Architecture & Persistence ADR

This document records the architecture, database technology evaluation, schema design, concurrency guarantees, migrations, seed management, and backup/recovery strategy implemented in **Phase 5 — Persistence and data architecture**.

---

## 1. Architecture Decision Record (ADR): Relational (PostgreSQL / SQLite) vs. DynamoDB

**Status:** Accepted  
**Context:** Through Phase 4, ShaadiSetu stored all state in `InMemoryRepository` (with cursor pagination modeled after DynamoDB). Phase 5 requires durable storage across restarts, relational integrity across 10 entity types, atomic multi-row writes for seating plans (356–1,000+ assignments), optimistic concurrency protection, ad-hoc guest filtering, and immutable audit history.

### Evaluation Matrix

| Criterion | PostgreSQL (prod) + SQLite WAL (local) | Amazon DynamoDB |
| --- | --- | --- |
| **Multi-item atomic transactions** | Native ACID transactions of arbitrary size (356+ seat assignments + plan metadata + audit log commit atomically). | `TransactWriteItems` is hard-limited to **100 items / 4 MB** — a single 356-guest plan save **cannot** execute atomically. |
| **Relational & cross-event integrity** | Native composite foreign keys (`(event_id, guest_id)`, `(event_id, table_id)`, `(event_id, zone_id)`), `UNIQUE(plan_id, table_id, seat_index)`, `UNIQUE(event_id, version)`, `CHECK(guest_a_id < guest_b_id)`. | No foreign keys or cross-item uniqueness checks; all invariants must be re-implemented defensively in app code with complex condition items. |
| **Concurrency & locking** | `SELECT ... FOR UPDATE` (PostgreSQL) / `BEGIN IMMEDIATE` (SQLite) + `revision`/`version` optimistic checks prevent lost updates and competing plan activations. | Requires manual lock items / conditional writes per partition; chair swaps across two guests risk partial states under load. |
| **Ad-hoc filtering & pagination** | Indexed SQL `WHERE` clauses combine `search`, `group_id`, `rsvp_status`, `side`, `is_elderly`, `needs_wheelchair`, and `meal_tag` freely. | Requires proliferating GSIs or expensive table scans with `FilterExpression`. |
| **Local dev & Mac isolation** | SQLite WAL (`.local-data/shaadisetu.db`) runs zero-daemon inside the workspace with identical SQLAlchemy 2.x models and Alembic migrations; zero Docker/Homebrew required. | Requires DynamoDB Local (JVM + container/binary) and diverges from local relational semantics. |
| **Future multi-user / RBAC (Phase 6)** | Straightforward joins across `users`, `event_members`, `roles`, and `events` with transactional invite/permission checks. | Complex access-pattern redesigns as collaboration and analytics queries evolve. |
| **Managed AWS hosting (Phase 7)** | Amazon RDS / Aurora PostgreSQL (automated snapshots, PITR, Multi-AZ). | Serverless pay-per-request, lower idle cost at tiny traffic (primary advantage, outweighed by correctness gaps above). |

### Decision

Adopt a **relational database architecture** using **SQLAlchemy 2.x + Alembic**:
- **Production target (Phase 7):** PostgreSQL (`SHAADISETU_STORAGE_BACKEND=postgres`, `SHAADISETU_DATABASE_URL=postgresql+psycopg://...`, optional driver in `backend/requirements-postgres.txt`).
- **Local default (Phases 5–6):** File-backed SQLite in **WAL mode** with `PRAGMA foreign_keys = ON`, `PRAGMA synchronous = NORMAL`, `PRAGMA busy_timeout = 5000`, and `BEGIN IMMEDIATE` write transactions stored strictly at `.local-data/shaadisetu.db`.
- **Unit test fallback:** `InMemoryRepository` remains available via `SHAADISETU_STORAGE_BACKEND=memory` and is tested against the same repository contract suite (`backend/tests/test_repository.py`).

---

## 2. Relational Schema & ER Diagram

All 10 normalized tables are defined in `backend/app/db/orm.py` and created by Alembic migration `backend/alembic/versions/0001_initial_schema.py`.

```mermaid
erDiagram
    events ||--o{ venue_zones : "has"
    events ||--o{ venue_fixtures : "has"
    events ||--o{ venue_tables : "has"
    events ||--o{ guests : "has"
    events ||--o{ guest_conflicts : "has"
    events ||--o{ seating_plans : "has"
    events ||--o{ venue_layout_snapshots : "has"
    events ||--o{ audit_logs : "tracks"
    events }o--o| seating_plans : "active_plan_id"
    venue_zones ||--o{ venue_tables : "contains (RESTRICT)"
    guests ||--o{ guest_conflicts : "guest_a / guest_b (CASCADE)"
    seating_plans ||--o{ seat_assignments : "contains (CASCADE)"
    guests ||--o{ seat_assignments : "assigned (CASCADE)"
    venue_tables ||--o{ seat_assignments : "seats (RESTRICT)"
```

### Key Integrity Guarantees & Indexes

- **`events`**: `version >= 1` optimistic concurrency token, `active_plan_id` FK (`ON DELETE SET NULL`), venue dimension checks, index `(created_at, event_id)`.
- **`venue_zones` / `venue_fixtures`**: normalized child tables with `(event_id, zone_id)` / `(event_id, fixture_id)` PKs and `position` ordering.
- **`venue_tables`**: composite unique `(event_id, table_id)` and case-insensitive `(event_id, label_lower)`; composite FK `(event_id, zone_id) -> venue_zones` (`ON DELETE RESTRICT`); label-swap safe in-place diffing inside `put_tables`.
- **`guests`**: composite unique `(event_id, guest_id)`; filtered query indexes on `(event_id, name_lower, guest_id)`, `(event_id, rsvp_status)`, `(event_id, group_id)`, `(event_id, side)`, `(event_id, needs_wheelchair)`.
- **`guest_conflicts`**: canonical `CHECK (guest_a_id < guest_b_id)`, `UNIQUE (event_id, guest_a_id, guest_b_id)`, composite FKs to `guests` (`ON DELETE CASCADE`).
- **`seating_plans`**: `UNIQUE (event_id, version)`, `revision >= 1` optimistic lock token, `baseline_plan_id` / `baseline_revision` stale-plan guard.
- **`seat_assignments`**: PK `(plan_id, guest_id)`, `UNIQUE (plan_id, table_id, seat_index)` (physically prevents double-booked chairs), composite FKs to `seating_plans` (`CASCADE`), `guests` (`CASCADE`), and `venue_tables` (`RESTRICT`).
- **`venue_layout_snapshots`**: immutable point-in-time JSON snapshots of zones, fixtures, and tables so restoring stays independent of live table/zone renames.
- **`audit_logs`**: immutable per-event change log with `entity_type`, `entity_id`, `action`, `actor` (ready for Phase 6 user IDs), `summary`, `details_json`, and index `(event_id, created_at, audit_id)`.

---

## 3. Transactions & Concurrency Control

1. **Thread-local re-entrant transactions (`repo.transaction()`)**:
   - SQLite uses `isolation_level=None` with a `begin` listener emitting `BEGIN IMMEDIATE` for write transactions (eliminating read-to-write upgrade deadlocks) and plain `BEGIN` for standalone reads (concurrent WAL readers).
   - PostgreSQL uses `SELECT ... FOR UPDATE` row locks on `events` and `seating_plans`.
   - Nested `transaction()` calls use SQL `SAVEPOINT`s (`session.begin_nested()`).
2. **Solver runs outside DB locks**: `OptimizationService.generate_plan` runs OR-Tools CP-SAT outside any transaction, then opens a short ACID write transaction to allocate the next `version` (guarded by `UNIQUE(event_id, version)`), insert the plan + all assignments, optionally set `active_plan_id`, and emit audit logs.
3. **Atomic chair swaps & table label swaps**:
   - `save_plan_and_assignments` replaces assignment rows for the target plan inside one transaction so two guests swapping chairs never trip `UNIQUE(plan_id, table_id, seat_index)` mid-update.
   - `put_tables` stages temporary `label_lower` values before applying final labels so swapping `VIP-1` ↔ `VIP-2` succeeds cleanly.
4. **Optimistic locking (`409 Conflict`)**:
   - Optional `expected_version` on `PATCH /events/{id}` and `PUT /events/{id}/layout`.
   - Optional `expected_revision` on `PATCH /plans/{id}/move`, `PATCH /plans/{id}/seat`, and `PATCH /plans/{id}/assignments/{guest_id}/lock`.
   - `ConcurrencyConflictError` subclasses `ConflictError` and returns HTTP `409`.
5. **Atomic plan activation**: `POST /plans/{id}/activate` locks the event + candidate + current active plan inside one transaction, re-validates `(baseline_plan_id, baseline_revision)` and all hard constraints, then activates + records `plan.activated`. Under two concurrent activations from the same baseline, exactly one returns `200` and the other returns `422`.

---

## 4. Configuration (`SHAADISETU_*`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `SHAADISETU_STORAGE_BACKEND` | `sqlite` | `sqlite`, `postgres`, or `memory` |
| `SHAADISETU_DATABASE_URL` | `<repo>/.local-data/shaadisetu.db` (for sqlite) | Full SQLAlchemy connection URL (required for `postgres`) |
| `SHAADISETU_SQLITE_BUSY_TIMEOUT_MS` | `5000` | SQLite busy wait before raising `ConcurrencyConflictError` |
| `SHAADISETU_AUTO_MIGRATE` | `true` | Automatically run `alembic upgrade head` on startup |
| `SHAADISETU_DB_POOL_SIZE` / `MAX_OVERFLOW` | `5` / `10` | SQLAlchemy connection pool sizing for PostgreSQL |
| `SHAADISETU_BACKUP_DIR` | `<repo>/.local-data/backups` | Local directory for SQLite backups |

---

## 5. Migrations, Seed CLI & Backup/Recovery Runbook

Always activate the workspace toolchain first (`source scripts/env.sh`).

### Database Migrations (Alembic)

```bash
# Check current revision or apply migrations manually
alembic -c backend/alembic.ini current
alembic -c backend/alembic.ini upgrade head
alembic -c backend/alembic.ini downgrade base
```

### Seed Data CLI

```bash
# Idempotently migrates the DB and seeds the 400-guest demo wedding
PYTHONPATH=backend python -m app.db.seed --seed 42
```

### Backup & Recovery (SQLite Local)

Uses SQLite's online backup API (safe under active WAL writes), SHA-256 sidecar checksums, and `PRAGMA integrity_check`:

```bash
# Create verified online backup into .local-data/backups/
PYTHONPATH=backend python -m app.db.backup create --label pre-demo

# List backups
PYTHONPATH=backend python -m app.db.backup list

# Verify checksum + SQLite integrity
PYTHONPATH=backend python -m app.db.backup verify .local-data/backups/<file>.db

# Restore (stop running server first; automatically takes a pre-restore safety backup)
PYTHONPATH=backend python -m app.db.backup restore .local-data/backups/<file>.db
```

### Backup & Recovery (PostgreSQL / AWS RDS — Phase 7)

- Enable automated RDS backups with Point-in-Time Recovery (PITR) and Multi-AZ for production.
- Logical snapshot before risky schema migrations:
  - Backup: `pg_dump --format=custom --file=shaadisetu.dump "$DATABASE_URL"`
  - Restore: `pg_restore --clean --if-exists --dbname="$DATABASE_URL" shaadisetu.dump`
- Rehearsal: verify restores periodically in an isolated staging DB before running `alembic upgrade head`.

---

## 6. New & Updated API Surface

- **`GET /api/v1/health`**: now includes `storage_backend` (`sqlite` / `postgres` / `memory`), `database_ready`, and `alembic_revision`.
- **`GET /api/v1/events/{event_id}/audit-logs`**: cursor-paginated immutable audit log endpoint with optional `entity_type` and `action` filters.
- **`Event`** response includes `version` and `updated_at`; **`VenueLayoutResponse`** includes `event_version`.
- Optional optimistic-lock fields: `expected_version` (`PATCH /events/{id}`, `PUT /events/{id}/layout`) and `expected_revision` (`PATCH /plans/{id}/move`, `PATCH /plans/{id}/seat`, `PATCH /plans/{id}/assignments/{guest_id}/lock`).
