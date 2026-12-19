# ShaadiSetu — Project Documentation (Phases 1 through 3B)

Comprehensive technical documentation covering everything implemented, verified, and shipped in **ShaadiSetu** from Phase 1 through Phase 3B (`main` commit `9c6503e`).

---

## 1. Project Overview & Scope

**ShaadiSetu** is an intelligent Indian wedding seating and accessibility planning workspace. It manages wedding events, floor-plan tables and environmental zones, multi-generational guest directories with RSVP and dietary metadata, symmetric do-not-seat-together conflicts, and a constraint-based seating optimization engine powered by Google OR-Tools CP-SAT with candidate plan review, manual reassignment validation, persistent seat locking, and baseline revision stale-plan protection.

### Git Repository & Branch State
- **Remote:** `https://github.com/AnujSule/shaadisetu.git` (`origin`)
- **Commit History (`main`):**
  1. `b640eee` — *Phase 1: isolated runtimes, FastAPI models/in-memory repo, and React Vite health check*
  2. `788d050` — *Phase 2: wedding CRUD, 400-guest deterministic seeder, and ShaadiSetu dashboard*
  3. `e403ece` — *Phase 3A: OR-Tools CP-SAT seating optimizer, diagnostics, explainability, and audit fixes*
  4. `9c6503e` — *Phase 3B: interactive seating UI, manual moves, locks, comparison, and revision stale-plan guard* (current `HEAD` on `main` and `feat/phase3b-seating-ui`)

---

## 2. Workspace Isolation & Development Toolchain

All runtimes, virtual environments, build caches, and temporary data live strictly inside `/Users/anujsule/Desktop/WinterHacks/` with zero global modifications:

- **`.tools/`** — Workspace-isolated `Node.js` (`v22.24.0`), `uv`, and `Python 3.11` (`3.11.18`) installed via `scripts/setup_runtimes.sh`.
- **`.venv/`** — Python `3.11.18` virtual environment (`fastapi>=0.115.0,<1.0.0`, `uvicorn[standard]>=0.32.0,<1.0.0`, `pydantic>=2.7.0,<3.0.0`, `pydantic-settings>=2.4.0,<3.0.0`, `httpx>=0.27.0,<0.29.0`, `ortools>=9.10.0`, `pytest>=8.3.0,<9.0.0`).
- **`.cache/`** — Redirected `XDG_CACHE_HOME`, `XDG_DATA_HOME`, `PIP_CACHE_DIR`, `UV_CACHE_DIR`, `npm_config_cache`, `npm_config_userconfig`, `VITE_CACHE_DIR`, and `TMPDIR`.
- **`.local-data/`** — Reserved for local data storage (gitignored).
- **`scripts/env.sh`** — Activation script (supports `bash` and `zsh`) exporting all isolated cache directories and prepending `.tools/node/bin` and `.tools/bin` to `PATH`.
- **`frontend/` dependencies (`frontend/package.json`)**:
  - Runtime: `react ^18.3.1`, `react-dom ^18.3.1`
  - Tooling/Tests: `vite ^6.0.11`, `typescript ^5.6.3`, `tailwindcss ^3.4.15`, `vitest ^2.1.8`, `@testing-library/react ^16.1.0`, `@testing-library/jest-dom ^6.6.3`, `jsdom ^25.0.1`

### Local Commands
```bash
# 1. Activate workspace-isolated toolchain & caches
source scripts/env.sh

# 2. Run backend tests (51 tests)
cd backend && pytest

# 3. Run frontend tests (8 tests) & production build (tsc -b && vite build)
npm --prefix frontend test
npm --prefix frontend run build

# 4. Run local servers (Vite proxies /api/* -> http://127.0.0.1:8000)
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
npm --prefix frontend run dev
```

---

## 3. Repository Architecture

```text
WinterHacks/
├── .gitignore
├── README.md
├── DOCUMENTATION.md
├── scripts/
│   ├── env.sh                         # Workspace-isolated env & cache setup
│   └── setup_runtimes.sh              # Installs Node 22 LTS + Python 3.11 + .venv into .tools/.venv
├── backend/
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                    # FastAPI app factory + CORS + domain exception handlers
│   │   ├── config.py                  # Pydantic BaseSettings (SHAADISETU_* prefix)
│   │   ├── api/v1/
│   │   │   ├── router.py              # Root /api/v1 router
│   │   │   ├── deps.py                # Service dependency injection
│   │   │   ├── health.py              # GET /api/v1/health
│   │   │   ├── events.py              # Event CRUD + workspace + deterministic demo seeding
│   │   │   ├── venue.py               # VenueTable list/bulk-put/patch endpoints
│   │   │   ├── guests.py              # Guest CRUD + filtered/paginated listing
│   │   │   ├── conflicts.py           # Symmetric conflict CRUD
│   │   │   └── optimize.py            # Optimization, plan listing/detail, activation, move, lock, compare
│   │   ├── db/
│   │   │   ├── base.py                # EventRepository ABC (DynamoDB single-table & cursor compatible)
│   │   │   └── memory.py              # Thread-safe InMemoryRepository implementation
│   │   ├── models/
│   │   │   ├── domain.py              # Strict Pydantic domain entities & summary models
│   │   │   └── api.py                 # API request/response schemas decoupled from domain models
│   │   ├── optimizer/
│   │   │   ├── types.py               # OptimizationInput, SolverConfig, OptimizationOutput
│   │   │   ├── diagnostics.py         # Pre-flight structural checks + independent post-solve validator
│   │   │   ├── explain.py             # Condition-derived explanations, soft metrics, objective recomputation
│   │   │   └── engine.py              # Stateless OR-Tools CP-SAT model builder & solver
│   │   └── services/
│   │       ├── exceptions.py          # NotFoundError (404), ConflictError (409), DomainValidationError (422)
│   │       ├── event_service.py       # Event, guest, table, conflict business validation
│   │       ├── demo_seed.py           # Deterministic 400-guest, 44-table, 15-conflict Jaipur wedding seeder
│   │       └── optimization_service.py# Plan generation, candidate activation, moves, locks, comparison
│   └── tests/                         # 51 automated pytest tests across 10 test modules
└── frontend/
    ├── package.json
    ├── vite.config.ts                 # Vite dev server + /api proxy to localhost:8000
    ├── vitest.config.ts
    └── src/
        ├── App.tsx                    # Main workspace shell, header, event switcher, tabs
        ├── api/client.ts              # Typed fetch client + ApiError parsing
        ├── types/domain.ts            # TypeScript contracts matching backend schemas
        ├── App.test.tsx               # Phase 2 dashboard integration tests (3 tests)
        ├── SeatingPlanTab.test.tsx    # Phase 3B seating UI & state tests (5 tests)
        └── components/
            ├── OverviewCards.tsx      # Wedding summary cards
            ├── GuestsPanel.tsx        # Paginated, searchable, filterable guest directory
            ├── GuestModal.tsx         # Add/edit guest modal
            ├── VenueTablesPanel.tsx   # Venue table management UI
            ├── ConflictsPanel.tsx     # Symmetric guest conflict UI
            ├── EventModal.tsx         # Create/edit wedding modal
            └── seating/
                ├── SeatingPlanTab.tsx           # Seating workspace container, plan selector, workflows
                ├── SeatingOverviewCards.tsx     # Solver status, plan version/active badge, soft KPIs
                ├── OptimizerControlsPanel.tsx   # Solver time limit, trigger, weights, baseline inputs
                ├── PlanComparisonPanel.tsx      # Initial/candidate review, active comparison, approval CTA
                ├── SeatingTablesGrid.tsx        # Expandable table cards + zone/access/occupancy filters
                ├── GuestAssignmentInspector.tsx # Guest seating search + condition-derived explanations
                └── MoveGuestModal.tsx           # Backend-validated table reassignment dialog
```

---

## 4. Phase-by-Phase Implementation Summary

### Phase 1 — Foundation, Isolation & Health Parity
- Built isolated runtime installer (`scripts/setup_runtimes.sh`) and cache/toolchain activation (`scripts/env.sh`).
- Configured FastAPI (`backend/app/main.py`, `backend/app/config.py`) with `SHAADISETU_*` environment settings, CORS for `http://localhost:5173` and `http://127.0.0.1:5173`, and global exception handlers mapping `NotFoundError -> 404`, `ConflictError -> 409`, and `DomainValidationError -> 422`.
- Defined canonical Pydantic domain entities in `backend/app/models/domain.py` using UUID string validation (`EntityId`), trimmed non-empty strings (`NonEmptyStr`), ISO dates (`IsoDateStr`), finite coordinates (`FiniteCoord`), cursor-based `PageResult[T]`, and strict value bounds.
- Designed `EventRepository` (`backend/app/db/base.py`) to remain compatible with a future single-table DynamoDB implementation (`limit`/`cursor` pagination, separate `SeatAssignment` persistence decoupled from `SeatingPlan` metadata), backed initially by a thread-safe `InMemoryRepository` (`backend/app/db/memory.py`).
- Implemented `GET /api/v1/health` and bootstrapped the React + TypeScript + Vite + Tailwind frontend communicating with `/api/v1/health` through Vite's proxy.

### Phase 2 — Wedding Management, Validation & 400-Guest Demo Dataset
- **Services & Validation (`backend/app/services/event_service.py`):**
  - Event CRUD & workspace snapshot aggregation.
  - Guest CRUD with server-side filtering (`search`, `group_id`, `rsvp_status`, `side`, `is_elderly`, `needs_wheelchair`, `meal_tag`) and cursor pagination.
  - Bulk and partial `VenueTable` management (`capacity` in `[1, 24]`, shape `round|rect`, coordinates, `zone_id` reference checks, accessibility and thermal/draught comfort flags).
  - Symmetric `GuestConflict` management with canonical ID ordering (`guest_a_id < guest_b_id`), duplicate prevention, self-conflict prevention, same-event guest checks, and cascade conflict removal on guest deletion.
- **Deterministic Demo Seeder (`backend/app/services/demo_seed.py`):**
  - Generates a consistent wedding (`Ananya & Rohan — Royal Jaipur Wedding` at `Rambagh Palace Courtyard & Mandap Hall`, `2026-12-20`) with:
    - **5 floor-plan zones (`VenueZone`):** `zone_mandap_front`, `zone_royal_aisle`, `zone_grand_courtyard`, `zone_garden_pavilion`, `zone_terrace_lounge`.
    - **44 tables (440 total seats):** `8` Mandap Front `VIP-*` rectangular tables (accessible, warm, draught-free), `10` Royal Aisle `AISLE-*` round tables (accessible, warm, draught-free), `16` Grand Courtyard `HALL-*` round tables (warm, draught-free), `6` Garden Pavilion `GARDEN-*` round tables (breezy/draught), and `4` Terrace Lounge `TERRACE-*` round tables (breezy/draught) — 18 accessible tables providing 180 accessible seats.
    - **400 guests** across 48 family/friend groups (`20` Bride-side = 176 guests, `20` Groom-side = 174 guests, `8` Mutual = 50 guests), with elderly guests, wheelchair users, meal tags (`Vegetarian`, `Jain`, `Non-Veg`, `Vegan`, `Gluten-Free`), and deterministic RSVP splits (`356` confirmed, `24` `late_rsvp`, `20` `declined`).
    - **15 symmetric conflicts** between confirmed guests in distinct groups.
    - Repeated `POST /api/v1/events/seed-demo` calls with the same seed are idempotent (`created: false`, zero duplicates).
- **Dashboard Frontend (`frontend/src/`):**
  - Implemented warm-neutral (`#FAF7F2`) + deep maroon (`#6D1D3A`) SaaS UI with wedding switcher, summary `OverviewCards`, searchable/filterable `GuestsPanel`, `GuestModal`, `VenueTablesPanel`, `ConflictsPanel`, and `EventModal`.

### Phase 3A — OR-Tools CP-SAT Optimization Engine, Diagnostics & Explainability
- **CP-SAT Mathematical Formulation (`backend/app/optimizer/engine.py`):**
  - Operates exclusively on `rsvp_status == CONFIRMED` guests ($G$) across venue tables ($T$). Non-confirmed (`pending`, `late_rsvp`, `declined`) guests are never assigned.
  - **Decision & Auxiliary Variables:**
    - $x_{g,t} \in \{0,1\}$: guest $g$ assigned to table $t$.
    - $y_{k,t} \in \{0,1\}$: bidirectional linked group indicator ($x_{g,t} \le y_{k,t}$ for all $g \in G_k$ and $y_{k,t} \le \sum_{g \in G_k} x_{g,t}$).
    - $s_b[t], s_g[t], \text{mix}[t] \in \{0,1\}$: bidirectional bride/groom side presence indicators and mixed-side equivalence ($\text{mix}[t] \le s_b[t]$, $\text{mix}[t] \le s_g[t]$, $s_b[t] + s_g[t] - 1 \le \text{mix}[t]$).
    - $\text{dev}[t] \in [0, \text{cap}(t)]$: exact absolute occupancy deviation via `AddAbsEquality`, where $\text{diff}[t] = \sum_g x_{g,t} - \tau_t$ and $\tau_t = \text{round}\left(\frac{|G|}{\sum_{t'} \text{cap}(t')} \cdot \text{cap}(t)\right)$.
    - $c_g \in \{0,1\}$: churn indicator for guests with valid previous assignments ($c_g + x_{g, t_{\text{prev}}(g)} = 1$).
  - **Hard Constraints (never relaxed):**
    1. Exact single table assignment per confirmed guest (`AddExactlyOne`).
    2. Table occupancy $\le \text{cap}(t)$.
    3. Wheelchair users assigned only where `table.is_wheelchair_accessible == True`.
    4. Symmetric conflicts separated ($x_{a,t} + x_{b,t} \le 1$).
    5. Explicitly locked seats pinned ($x_{g, t_{\text{locked}}(g)} = 1$).
  - **Weighted Linear Soft Objective (Minimize):**
    $$w_{\text{group}} \sum_{k \in K} \left(\sum_{t \in T} y_{k,t} - 1\right) + w_{\text{elderly}} \sum_{g \in G_{\text{elderly}}} \sum_{t \in T} p_{\text{comfort}}(t)\, x_{g,t} + w_{\text{balance}} \sum_{t \in T} \text{dev}[t] + w_{\text{side}} \sum_{t \in T} \text{mix}[t] + w_{\text{churn}} \sum_{g \in G_{\text{prev}}} c_g$$
    Default `OptimizerWeights`: `group_split_weight=100`, `elderly_comfort_weight=35`, `occupancy_imbalance_weight=10`, `side_cohesion_weight=5`, `churn_weight=80`.
  - **Status Mapping:** Distinct handling for `OPTIMAL`, `FEASIBLE` (best valid solution found before `time_limit_sec`), `INFEASIBLE`, `UNKNOWN` (timeout without solution), and `MODEL_INVALID`. Only `OPTIMAL` and `FEASIBLE` plans are ever persisted.
- **Pre-Flight Diagnostics & Independent Validation (`backend/app/optimizer/diagnostics.py`):**
  - Pre-flight checks establish deterministic structural infeasibilities (`CROSS_EVENT_TABLE`, `CROSS_EVENT_GUEST`, `NO_TABLES_CONFIGURED`, `INSUFFICIENT_TOTAL_CAPACITY`, `INSUFFICIENT_WHEELCHAIR_CAPACITY`, locked-guest capacity/accessibility/conflict violations).
  - Independent CP-SAT-free post-solve validator (`validate_solution`) verifies every assignment, non-confirmed exclusion, capacity, wheelchair access, the complete conflict set, locked seats, cross-event ownership, valid `seat_index` bounds/uniqueness, plus independent `recompute_objective_score` verification.
- **Explainability & Normalized Metrics (`backend/app/optimizer/explain.py`):**
  - Computes normalized `group_cohesion_pct` using $\frac{m_k - 1}{n_k - 1}$ for multi-member confirmed groups ($n_k \ge 2$), separate `group_split_count`, `elderly_comfort_pct`, and `stability_pct`.
  - Generates deterministic per-assignment `reasons` and `soft_penalties` directly from realized seating conditions (never claiming unachieved group unity or elderly comfort).

### Phase 3B — Candidate Lifecycle, Manual Reassignment, Locking, Comparison, Stale Protection & Seating UI
- **Backend Orchestration (`backend/app/services/optimization_service.py`):**
  - **Candidate Persistence & Explicit Activation:** `POST /optimize` supports `activate: bool` (defaults to `true` for backward compatibility; UI passes `false` for candidate review). Candidates do not overwrite `event.active_plan_id` until `POST /plans/{plan_id}/activate` passes validation. Failed activations never mutate active state.
  - **Manual Reassignment (`PATCH /plans/{plan_id}/move`):** Validates event/plan ownership, confirmed RSVP status, target table capacity, wheelchair accessibility, symmetric conflicts, and lock state (`409 Conflict` if locked). Tracks `is_manual=True` separately from `is_locked`, records `changed_from_table_id`, recomputes metrics/explanations/objective, and validates the whole plan in memory before atomic write.
  - **Persistent Locking (`PATCH /plans/{plan_id}/assignments/{guest_id}/lock`):** Locks or unlocks a confirmed guest atomically in memory + storage. Subsequent optimizer runs inherit locks from `previous_plan_id` or `event.active_plan_id` (unless overridden in `locked_assignments`).
  - **Server-Side Comparison (`GET /plans/{plan_id}/compare`):** Compares any candidate against `baseline_plan_id` (defaulting to active plan when comparing a non-active candidate), categorizing `changed_guests`, `unchanged_count`, `newly_assigned_guests`, `removed_or_unconfirmed_guests`, `unassigned_confirmed_guests`, `table_occupancy_deltas`, `cohesion_delta_pct`, and `elderly_comfort_delta_pct`.
  - **Revision-Based Stale-Plan Protection:**
    - Persisted `SeatingPlan` records initialize `revision=1` and capture `baseline_plan_id` and `baseline_revision` at generation time.
    - Manual moves (`move_guest`) and lock/unlock updates (`set_assignment_lock`) increment `plan.revision` (`plan.revision + 1`) and update `updated_at`.
    - `activate_plan` checks that the candidate's `(baseline_plan_id, baseline_revision)` still matches `(event.active_plan_id, active_plan.revision)` whenever activating a non-active plan — rejecting candidates outdated by active-plan edits OR by another candidate having been activated first (`422`), without mutating active state.
- **Interactive Seating Plan Frontend (`frontend/src/components/seating/`):**
  - `SeatingPlanTab`: Plan version selector (`vN · Active` vs `Candidate`), active/candidate workflow state management, and `"Compare active plan with..."` opt-in comparison for active plans.
  - `SeatingOverviewCards`: Displays solver status badge, `Active Plan` vs `Candidate Draft (Not Active)`, optimality status, execution time, objective score, moved guest count, confirmed seated/unassigned counts, table occupancy, group cohesion + splits, and elderly comfort.
  - `OptimizerControlsPanel`: Configurable time limit (`1–60s`), `initial` vs `late_rsvp` trigger, soft objective weights (`group_split_weight`, `elderly_comfort_weight`, `occupancy_imbalance_weight`, `side_cohesion_weight`, `churn_weight`), baseline plan selector, loading indicator, and distinct `INFEASIBLE` / `UNKNOWN` / `MODEL_INVALID` diagnostics panels.
  - `PlanComparisonPanel`: Cleanly separates three states:
    1. `"Candidate Review & Approval"` (non-active candidate when an active plan exists, with comparison metrics and `"Approve & Activate Plan"` for `optimal`/`feasible` status).
    2. `"Initial Plan Review & Approval"` (when no active plan exists yet, explaining that activating will establish the first baseline).
    3. `"Active Plan Comparison"` (read-only comparison when viewing an active plan; Candidate Review and the Activate button are never shown for the active plan).
  - `SeatingTablesGrid`, `GuestAssignmentInspector`, `MoveGuestModal`: Expandable table cards with zone/accessibility/occupancy/open-seat filters, `Manual` and `Locked` badges, guest search with backend-derived `reasons`/`soft_penalties`, lock/unlock button, and backend-validated table move dialog.

---

## 5. REST API Reference (`/api/v1`)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | Service health, environment, storage backend, Python version |
| `POST` | `/api/v1/events` | Create wedding event (`201`) |
| `GET` | `/api/v1/events` | Cursor-paginated event list |
| `GET` | `/api/v1/events/{event_id}` | Full event workspace snapshot + summary stats |
| `PATCH` | `/api/v1/events/{event_id}` | Update wedding metadata or `VenueZone` list |
| `POST` | `/api/v1/events/seed-demo` | Idempotent 400-guest, 44-table, 15-conflict demo seeder |
| `POST` | `/api/v1/events/{event_id}/seed-demo` | Deterministically populate existing event with demo dataset |
| `GET` | `/api/v1/events/{event_id}/tables` | Cursor-paginated venue tables |
| `PUT` | `/api/v1/events/{event_id}/tables` | Bulk create/replace/update venue tables |
| `PATCH` | `/api/v1/events/{event_id}/tables/{table_id}` | Partial update for one table |
| `GET` | `/api/v1/events/{event_id}/guests` | Filtered & cursor-paginated guest directory |
| `POST` | `/api/v1/events/{event_id}/guests` | Add guest (`201`) |
| `PATCH` | `/api/v1/events/{event_id}/guests/{guest_id}` | Update guest RSVP, group, dietary, or accessibility fields |
| `DELETE` | `/api/v1/events/{event_id}/guests/{guest_id}` | Delete guest & cascade-delete referencing conflicts (`204`) |
| `GET` | `/api/v1/events/{event_id}/conflicts` | Cursor-paginated symmetric guest conflicts |
| `POST` | `/api/v1/events/{event_id}/conflicts` | Create symmetric conflict (`201`; `409` duplicate, `422` self/missing) |
| `DELETE` | `/api/v1/events/{event_id}/conflicts/{conflict_id}` | Remove conflict (`204`) |
| `POST` | `/api/v1/events/{event_id}/optimize` | Generate & validate CP-SAT plan (`activate=true/false`) |
| `GET` | `/api/v1/events/{event_id}/plans` | Cursor-paginated persisted seating plans |
| `GET` | `/api/v1/events/{event_id}/plans/{plan_id}` | Retrieve plan metadata, assignments, and computed summary |
| `POST` | `/api/v1/events/{event_id}/plans/{plan_id}/activate` | Explicitly activate validated candidate (`422` if stale/invalid) |
| `PATCH` | `/api/v1/events/{event_id}/plans/{plan_id}/move` | Backend-validated manual guest table move (bumps revision) |
| `PATCH` | `/api/v1/events/{event_id}/plans/{plan_id}/assignments/{guest_id}/lock` | Lock or unlock a guest assignment (bumps revision) |
| `GET` | `/api/v1/events/{event_id}/plans/{plan_id}/compare` | Server-side diff vs `baseline_plan_id` |

---

## 6. Automated Test & Build Verification (Current State)

All checks below were executed after the final Phase 3B commit (`9c6503e`):

- **Backend `pytest -v` (`Python 3.11.18`, `.venv`):** **51 passed** (1 deprecation warning from Starlette `TestClient` about `httpx`, 0 failures, 0 skipped) across 10 test suites:
  - `tests/test_demo_seed.py` (3 tests): 400-guest dataset consistency, idempotent re-seeding, cross-instance seed determinism.
  - `tests/test_events_api.py` (2 tests): event CRUD, cursor pagination, 404 handling.
  - `tests/test_guests_api.py` (3 tests): guest CRUD + cascade conflict cleanup, search/filter/pagination, validation errors.
  - `tests/test_health.py` (1 test): health endpoint parity.
  - `tests/test_models.py` (5 tests): settings defaults, canonical conflicts, decoupled assignments, strict domain validation.
  - `tests/test_optimize_api.py` (6 tests): plan persistence, unpersisted infeasibility, 400-guest demo optimization audit, non-locked previous assignment mobility, RSVP lock rejection & active plan preservation, plan pagination.
  - `tests/test_optimizer_engine.py` (16 tests): RSVP filtering, hard constraints, locked seats, soft cohesion/comfort, incremental churn, infeasibility diagnostics, `UNKNOWN`/`FEASIBLE`/`MODEL_INVALID` handling, empty guests, single-worker determinism, explanation accuracy, cohesion math, validator ownership/seat-index checks, and solver-vs-recomputed objective parity.
  - `tests/test_repository.py` (3 tests): CRUD pagination, invalid cursor `ValueError`, individual seat assignment & workspace aggregation.
  - `tests/test_seating_management_api.py` (10 tests): candidate activation & cross-event rejection, manual move constraint enforcement & atomicity, persistent lock/unlock inheritance, plan comparison diffing (including unassigned confirmed vs declined/removed guests), multi-candidate plan isolation, and baseline revision stale-plan protection across manual moves, lock/unlock toggles, competing candidate activation, and unchanged baseline success.
  - `tests/test_venue_and_conflicts_api.py` (2 tests): table validation and symmetric conflict duplicate/self checks.
- **Frontend `vitest run` (`Node v22.24.0`, `.tools/node`):** **2 test files passed, 8 tests passed**:
  - `src/App.test.tsx` (3 tests): empty state & demo seeding, guest search/RSVP filters + adding guests, backend error banner.
  - `src/SeatingPlanTab.test.tsx` (5 tests): plan metrics/filters/explanations, candidate generation/comparison/activation + `INFEASIBLE`/`UNKNOWN` states, lock protection + backend move validation errors, loading state + `Manual` badge moves, and active/candidate/initial-plan review state separation.
- **TypeScript & Production Vite Build (`tsc -b && vite build`):** Exited with code `0`, `41 modules transformed`, produced `dist/index.html` (`0.49 kB`), `dist/assets/index-B5bt1h3-.css` (`18.92 kB`), and `dist/assets/index-BQsulWbo.js` (`231.94 kB`).

---

## 7. Known Scope Boundaries & Next Phase Readiness (Phase 4+)

> **Update:** Phase 4 (the interactive visual seating editor) has since been implemented. See [PHASE4_CHANGES.md](PHASE4_CHANGES.md) for the full change list and verification results.

The following were intentionally deferred beyond Phase 3B and remain out of scope until Phase 4+:
- Interactive SVG / Canvas venue floor-plan editor (visual zone overlay, drag-and-drop tables and guests directly on `x`/`y` coordinates).
- DynamoDB repository implementation (`DynamoDBRepository` implementing `EventRepository` in `backend/app/db/`), Lambda container image (`Dockerfile` + Mangum), API Gateway, and AWS Amplify deployment.
- Notice: `DOCUMENTATION.md` was created after commit `9c6503e` and sits untracked locally unless committed in the next step.
