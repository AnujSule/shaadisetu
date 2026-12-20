# ShaadiSetu

**Live Demo:** **[https://d3lbf68ocm7e2v.cloudfront.net](https://d3lbf68ocm7e2v.cloudfront.net)** · **API Docs:** **[https://d3lbf68ocm7e2v.cloudfront.net/docs](https://d3lbf68ocm7e2v.cloudfront.net/docs)**

**ShaadiSetu** is an intelligent wedding seating optimization, interactive floor-plan design, and multi-organizer collaboration platform built for complex multi-day Indian weddings.

Planning seating for hundreds of guests across multi-generational families involves hard constraints that spreadsheets fail to manage — wheelchair accessibility, elderly thermal comfort near draughts or open gardens, strict interpersonal separations, late RSVPs, and evolving venue layouts. ShaadiSetu models seating as an exact constraint-satisfaction problem using **Google OR-Tools CP-SAT**, pairs it with a **top-down interactive SVG floor-plan editor**, persists every change in a **transactional relational database**, and supports **role-based team collaboration with real-time WebSocket updates**.

---

## Visual Tour

### 1. Organizer Authentication
Memory-hard `scrypt` password hashing with server-side `HttpOnly` sessions for multi-organizer workspaces.

![Organizer Sign In and Registration](docs/screenshots/1.png)

### 2. Wedding Overview & 400-Guest Directory
Real-time capacity, accessibility, and RSVP tracking alongside a searchable, filterable guest directory (including a one-click deterministic 400-guest, 44-table Jaipur wedding dataset).

![Wedding Dashboard and 400-Guest Directory](docs/screenshots/2.png)

### 3. Venue Tables & Environmental Comfort Zones
Table management across physical venue zones (`Mandap Front`, `Royal Aisle`, `Grand Courtyard`, `Garden Pavilion`, `Terrace Lounge`) tracking capacity, coordinates, wheelchair routes, and warm/draught-free attributes.

![Venue Tables and Comfort Zones](docs/screenshots/3.png)

### 4. Constraint-Based Seating Optimizer & Candidate Review
Generate optimal or best-feasible seating plans within a configurable time budget, tune soft objective weights, review candidate diffs before activation, and inspect condition-derived explanations per guest.

![Seating Optimizer and Candidate Review](docs/screenshots/4.png)

### 5. Interactive Top-Down Visual Floor Plan Editor
Top-down SVG canvas showing venue walls, entrances, exits, mandap/stage, dance floor, buffet, bar, pathways, tables, and individual guest chairs — supporting zoom/pan, grid snapping, table rotation/resizing, collision detection, chair-level drag-and-drop, named layout snapshots, and 100-step undo/redo.

![Interactive Top-Down Visual Floor Plan](docs/screenshots/5.png)

### 6. Team Collaboration, RBAC & Audit History
Four-tier role-based access control (`Owner`, `Admin`, `Planner`, `Viewer`), email-matched one-time invitation tokens, real-time WebSocket sync banners, and an immutable per-event audit log.

![Team Collaboration and Audit Log](docs/screenshots/6.png)

### 7. AWS Cloud Observability
Production deployment monitored with CloudWatch alarms and operational telemetry across RDS PostgreSQL, ECS Fargate, and Application Load Balancer targets.

![AWS CloudWatch Operational Dashboard](docs/screenshots/7.png)

---

## Core Capabilities

### Constraint-Based Seating Optimization (`OR-Tools CP-SAT`)
- **Hard Constraints (Never Relaxed):**
  - Every `CONFIRMED` guest receives exactly one seat; `PENDING`, `LATE_RSVP`, and `DECLINED` guests are excluded.
  - Table capacities are strictly respected.
  - Wheelchair users are placed exclusively at wheelchair-accessible tables.
  - Symmetric "must not sit together" guest conflicts are strictly separated.
  - Pinned/locked guest assignments remain fixed across re-optimizations.
- **Configurable Soft Objectives:**
  - **Group Cohesion:** Bidirectional binary linking (`y[k,t]`) keeps families and friend clusters unified, measured cleanly via normalized subgroup cohesion `(m_k - 1) / (n_k - 1)`.
  - **Elderly Comfort:** Prioritizes warm, draught-free zones for elderly guests.
  - **Table Balance:** Minimizes exact linear absolute deviation from proportional table occupancy (`AddAbsEquality`).
  - **Side Cohesion & Incremental Churn:** Gently minimizes bride/groom table mixing and preserves existing placements during late-RSVP re-optimization.
- **Diagnostics & Explainability:** Pre-flight structural checks pinpoint exact capacity or accessibility bottlenecks before solving, an independent post-solve validator verifies every returned solution outside CP-SAT, and every assignment includes deterministic explanations derived strictly from realized seating conditions.

### Candidate Lifecycle, Manual Editing & Stale-Plan Protection
- New optimization runs generate **candidate plans** (`activate=false`) without overwriting the active wedding plan until explicitly approved.
- Organizers can manually drag guests between tables or individual chairs (with optional chair swaps or unseating) and lock/unlock specific seats; every manual edit passes full backend hard-constraint validation and atomically updates metrics.
- Every plan records its `(baseline_plan_id, baseline_revision)`. Manual reassignments and lock toggles increment plan revisions so outdated candidates are rejected (`422`) rather than silently overwriting newer edits.

### Interactive Floor-Plan Canvas
- Supports `round`, `rect`, `square`, and `oval` tables with automatic or custom footprints, individual chair slot positioning (`seatSlots`), 8 table purposes (`standard`, `head`, `sweetheart`, `vip`, `family`, `kids`, `elders`, `staff`), and 14 venue fixture types (`wall`, `entrance`, `exit`, `stage`, `mandap`, `dance_floor`, `buffet`, `bar`, `pathway`, `pillar`, `restroom`, `gift_table`, `dj_booth`, `obstacle`).
- Shared client and server geometry rules highlight overlaps, blocking-fixture collisions, and out-of-bounds placement in real time.

### Transactional Persistence & Multi-User Collaboration
- **ACID Relational Storage:** SQLAlchemy 2.x + Alembic supporting **SQLite (WAL mode)** for zero-setup local development and **PostgreSQL 16** for production, featuring composite foreign keys, chair uniqueness (`UNIQUE(plan_id, table_id, seat_index)`), `SELECT ... FOR UPDATE` / `BEGIN IMMEDIATE` row locking, and `expected_version` / `expected_revision` optimistic concurrency (`409 Conflict`).
- **Security & Live Collaboration:** `scrypt` password hashing, SHA-256 hashed session & invitation tokens, server-enforced RBAC dependencies, per-user isolated demo workspaces, and authenticated WebSockets (`GET /api/v1/events/{event_id}/ws`) broadcasting committed updates.

---

## Architecture & Tech Stack

```text
LOCAL DEV:
  React + Vite (:5173) ──(/api HTTP + WS proxy)──► FastAPI + OR-Tools (:8000) ──► SQLite WAL

PRODUCTION (AWS):
  Browser (HTTPS / WSS)
        │
        ▼
  Amazon CloudFront (TLS + Security Headers + Same-Origin Routing)
    ├── /*              ──► Amazon S3 (Private Frontend Bucket via OAC)
    └── /api/*, /docs*  ──► Application Load Balancer (CloudFront Prefix List + Origin Header Guard)
                                 │  HTTP + WebSocket Upgrade
                                 ▼
                            Amazon ECS on AWS Fargate (ARM64 Linux Container)
                                 │  TLS + Secrets Manager Credentials
                                 ▼
                            Amazon RDS PostgreSQL 16 (Private Subnets + Automated PITR Backups)
```

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, custom interactive SVG Floor-Plan Canvas, Vitest, Testing Library |
| **Backend** | Python 3.11, FastAPI, Pydantic v2, Uvicorn, WebSockets |
| **Optimizer** | Google OR-Tools CP-SAT |
| **Persistence** | SQLAlchemy 2.x, Alembic, SQLite (WAL), PostgreSQL 16 (`psycopg`), online backup CLI |
| **Cloud & CI/CD** | Terraform, Docker (`linux/arm64`), AWS (CloudFront, S3, ALB, ECS Fargate, ECR, RDS PostgreSQL, VPC & Flow Logs, Secrets Manager, SSM, CloudWatch, SNS, Budgets, IAM OIDC), GitHub Actions |

---

## Repository Structure

```text
WinterHacks/
├── .github/workflows/       # CI checks (tests, Alembic check, Docker build) & AWS OIDC deploy
├── backend/
│   ├── Dockerfile           # Non-root Python 3.11 + OR-Tools + psycopg ARM64 container
│   ├── alembic/             # Database schema migrations (0001_initial_schema, 0002_auth_and_collaboration)
│   ├── app/
│   │   ├── api/v1/          # REST & WebSocket routers (auth, events, venue, layout, guests, conflicts, optimize, collaboration, audit, health)
│   │   ├── db/              # Repository interface, SQLAlchemy + SQLite/Postgres repo, in-memory test repo, seed & backup CLIs
│   │   ├── models/          # Domain models & decoupled API schemas
│   │   ├── optimizer/       # CP-SAT model engine, pre-flight diagnostics, post-solve validator & explainability
│   │   └── services/        # Business logic, layout geometry, security, realtime hub, 400-guest demo seeder
│   └── tests/               # Backend test suite
├── frontend/
│   └── src/
│       ├── api/             # Typed REST & WebSocket API client
│       └── components/      # Auth, Dashboard, Seating Plan UI, SVG Floor Plan Canvas & Collaboration panels
├── infra/
│   ├── terraform/           # Modular AWS infrastructure stack
│   └── scripts/             # deploy.sh, pause.sh, resume.sh, backup_rds.sh, destroy.sh
├── docs/screenshots/        # Visual tour screenshots
└── scripts/                 # Workspace-isolated runtime installer (setup_runtimes.sh) & env activation (env.sh)
```

---

## Getting Started Locally

All runtimes (`Python 3.11`, `Node.js 22 LTS`), dependencies, caches, and local databases can run completely isolated inside the repository without modifying global system packages.

### 1. Setup & Activate Workspace Environment
```bash
# Optional: install isolated Python 3.11 + Node 22 LTS + .venv inside the repo
bash scripts/setup_runtimes.sh

# Activate local virtual environment, toolchain PATH, and cache directories
source scripts/env.sh

# Install dependencies
pip install -r backend/requirements.txt
npm --prefix frontend install
```

### 2. Run Backend & Frontend
Open two terminals at the repository root:

```bash
# Terminal 1 — FastAPI Backend (auto-runs Alembic migrations against .local-data/shaadisetu.db)
source scripts/env.sh
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — React + Vite Frontend (proxies /api/* HTTP & WebSocket calls to :8000)
source scripts/env.sh
npm --prefix frontend run dev
```

Open **[http://127.0.0.1:5173/](http://127.0.0.1:5173/)**, register an account via **Create Account**, and click **Load 400-Guest Demo** to explore a complete seeded wedding immediately.

### 3. Database & Verification Commands
```bash
source scripts/env.sh

# Run backend & frontend test suites and typecheck/build
cd backend && pytest
npm --prefix frontend test
npm --prefix frontend run build

# Database migrations, CLI seeding & online SQLite backups
alembic -c backend/alembic.ini upgrade head
PYTHONPATH=backend alembic -c backend/alembic.ini check
PYTHONPATH=backend python -m app.db.seed --seed 42
PYTHONPATH=backend python -m app.db.backup create --label manual
```

---

## Cloud Deployment (AWS + Terraform)

The `infra/terraform/` stack provisions an end-to-end production environment (CloudFront + S3 OAC + ALB + ECS Fargate ARM64 + RDS PostgreSQL 16 + Secrets Manager + SSM + CloudWatch + SNS + AWS Budgets + GitHub OIDC) while avoiding NAT Gateways to keep hackathon/demo hosting lean.

### Prerequisites
- Local `awscli` configured inside `.local-data/aws/` (via `source scripts/env.sh && aws configure`)
- `terraform` (`infra/terraform/terraform.tfvars.example` can be copied to `terraform.tfvars` to customize region, alert email, or compute sizing)
- Docker Desktop running locally to build and push the `linux/arm64` image to ECR

### Deployment & Lifecycle Scripts
```bash
source scripts/env.sh

# Provision AWS stack, build/push ARM64 Docker image, sync React build to S3, & verify /api/v1/health
bash infra/scripts/deploy.sh

# Pause ECS & RDS between demos to reduce hourly runtime costs
bash infra/scripts/pause.sh

# Resume RDS & ECS and verify health before a live demo
bash infra/scripts/resume.sh

# Trigger an on-demand RDS snapshot and archive metadata to S3
bash infra/scripts/backup_rds.sh

# Tear down all AWS resources cleanly
bash infra/scripts/destroy.sh
```

GitHub Actions workflows in `.github/workflows/` run automated CI (`ci.yml`) on every push/PR and support OIDC-authenticated AWS deployments (`deploy.yml`) when `AWS_DEPLOY_ROLE_ARN` and target resource variables are configured in GitHub repository settings.

---

## API Overview

Interactive Swagger documentation is available at `/docs` when running the backend. Key resource groups under `/api/v1`:

- **Health & Auth:** `/health`, `/auth/register`, `/auth/login`, `/auth/logout`, `/auth/me`, `/auth/invitations`, `/auth/invitations/accept`
- **Events & Demo Seeding:** `/events`, `/events/seed-demo`, `/events/{event_id}`, `/events/{event_id}/seed-demo`
- **Venue & Floor Plan:** `/events/{event_id}/tables`, `/events/{event_id}/layout`, `/events/{event_id}/layout/validate`, `/events/{event_id}/layout/snapshots`
- **Guests & Conflicts:** `/events/{event_id}/guests`, `/events/{event_id}/conflicts`
- **Seating Plans & Chairs:** `/events/{event_id}/optimize`, `/events/{event_id}/plans`, `/events/{event_id}/plans/{plan_id}/activate`, `/events/{event_id}/plans/{plan_id}/move`, `/events/{event_id}/plans/{plan_id}/seat`, `/events/{event_id}/plans/{plan_id}/assignments/{guest_id}/lock`, `/events/{event_id}/plans/{plan_id}/compare`
- **Collaboration & Audit:** `/events/{event_id}/members`, `/events/{event_id}/invitations`, `/events/{event_id}/transfer-ownership`, `/events/{event_id}/audit-logs`, and WebSocket `/events/{event_id}/ws`

---

## Further Documentation

- [Technical Reference & Optimization Model](DOCUMENTATION.md)
- [Visual Floor-Plan Editor Design Notes](PHASE4_CHANGES.md)
- [Relational Persistence Architecture & ADR](PHASE5_ARCHITECTURE.md)
- [Authentication, RBAC & Real-Time Collaboration](PHASE6_ARCHITECTURE.md)
- [AWS Infrastructure & Operations Runbook](PHASE7_DEPLOYMENT.md)
