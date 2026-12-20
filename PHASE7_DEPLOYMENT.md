# ShaadiSetu — Phase 7: AWS Production Architecture, Deployment & Operations

Complete technical record and operational runbook for **Phase 7 — Production infrastructure and deployment** on branch `feat/phase7-aws-deployment` (Account `878833450078`, Region `ap-south-1`).

---

## 1. Architecture Overview

Phase 7 keeps 100% of Phases 1–6 working with zero application rewrites — preserving **PostgreSQL ACID transactions** (`SQLAlchemy 2.x + Alembic`), **`HttpOnly; SameSite=Lax` session cookies**, **RBAC**, **Google OR-Tools CP-SAT**, and **WebSocket real-time collaboration** (`GET /api/v1/events/{event_id}/ws`) — while fitting inside **$25 of AWS credits**.

```text
[Browser: HTTPS & WSS]
        │
        ▼
[Amazon CloudFront (E20FTG1P5IEZFR)]  (TLS 1.2+, Managed-SecurityHeadersPolicy, SPA 403/404 -> /index.html)
   ├── Default /*              ──► [Amazon S3 Frontend Bucket] via Origin Access Control (SSE-S3, versioned)
   └── /api/*, /docs*, /openapi.json
                               ──► [Application Load Balancer] (SG locked to CloudFront Prefix List pl-9aa247f3 + X-Origin-Verify header)
                                        │  HTTP + WebSocket Upgrade (300s idle timeout, /api/v1/health check)
                                        ▼
                                   [Amazon ECS on AWS Fargate (ARM64)]  (public subnets + tight SG -> $0 NAT Gateway)
                                        │  TLS (rds.force_ssl=1) + Secrets Manager SHAADISETU_DATABASE_URL
                                        ▼
                                   [Amazon RDS PostgreSQL 16 (db.t4g.micro)]  (isolated private subnets, 7-day PITR backups)
```

### Why This Topology?
- **Unified Same-Origin HTTPS & WSS:** CloudFront routes static SPA files to S3 (`OAC`) and `/api/*` + WebSocket upgrades (`Managed-AllViewer` + `Managed-CachingDisabled`) to the ALB, so `SameSite=Lax` auth cookies and `buildEventWebSocketUrl` (`wss://<host>/api/v1/events/{id}/ws`) work out of the box.
- **Containerized Backend (`linux/arm64`):** `backend/Dockerfile` packages Python 3.11, compiled OR-Tools C++ libraries (`9.15.6755`), `psycopg[binary]`, SQLAlchemy, Alembic (`SHAADISETU_AUTO_MIGRATE=true`), and Uvicorn without hitting AWS Lambda's 250 MB ZIP limit or stateless WebSocket limits.
- **Credit-Efficient Networking:** ECS Fargate tasks run in public subnets with `assign_public_ip = true` and a strict Security Group accepting port `8000` **only** from the ALB Security Group — avoiding a ~$32/month NAT Gateway while keeping RDS PostgreSQL isolated in private subnets with zero internet route.

---

## 2. Workspace Isolation & Toolchain

All Phase 7 CLI tools, credentials, and state remain strictly inside `/Users/anujsule/Desktop/WinterHacks/` (gitignored):
- **AWS CLI (`awscli 1.46.3`):** installed inside `.venv/bin/aws`
- **Terraform (`v1.17.3`, `darwin_arm64`):** installed inside `.tools/bin/terraform`
- **Environment isolation ([scripts/env.sh](scripts/env.sh)):** sets `AWS_CONFIG_FILE` and `AWS_SHARED_CREDENTIALS_FILE` to `.local-data/aws/`, `TF_PLUGIN_CACHE_DIR` to `.cache/terraform/`, and `DOCKER_CONFIG` to `.local-data/docker/`.
- **Terraform state:** stored at `.local-data/terraform/terraform.tfstate` (excluded from Git via [.gitignore](.gitignore)).

---

## 3. Files Created & Modified in Phase 7

### Backend & Environment
- `backend/Dockerfile` — `python:3.11-slim` (`linux/arm64`) non-root `shaadisetu` container installing `requirements.txt` + `requirements-postgres.txt`, copying `alembic/` + `app/`, running Uvicorn on `:8000` with `--proxy-headers --forwarded-allow-ips=*`, and Docker `HEALTHCHECK`.
- `backend/.dockerignore` — excludes `.venv/`, caches, tests, `.local-data/`, and `.env*` from container context.
- `backend/app/main.py` — added `X-Request-ID` HTTP request logging middleware and masked JSON `500` exception handler (`detail` + `request_id`, logging stack traces cleanly to CloudWatch Logs).
- `backend/app/api/v1/health.py` & `backend/app/models/api.py` — extended `HealthResponse.status` to `Literal["ok", "degraded"]` and returned HTTP `503` when `repo.ping()` is `False` so ALB removes unhealthy containers.
- `backend/tests/test_prod_readiness_phase7.py` — 3 automated tests covering `prod` settings validation, `X-Request-ID` + masked `500` responses, and `503` degraded health checks.
- `backend/.env.example` & `frontend/.env.example` — environment templates for local and production deployments.

### Infrastructure as Code (`infra/terraform/`)
- `versions.tf` — Terraform `>= 1.6.0`, `hashicorp/aws ~> 5.60`, `hashicorp/random ~> 3.6`, default tags (`Project=ShaadiSetu`, `Environment=prod`, `ManagedBy=Terraform`, `Phase=7`).
- `variables.tf` & `outputs.tf` & `terraform.tfvars.example` — parameterized `ap-south-1`, `$25` budget, `db.t4g.micro`, `512 CPU / 1024 MiB` Fargate ARM64, alert email (`suleanuj2005@gmail.com`), and exported live URLs/IDs/ARNs.
- `network.tf` — VPC (`10.20.0.0/16`), 2 public subnets, 2 isolated private DB subnets, Internet Gateway, route tables, ALB/ECS/RDS Security Groups, and VPC Flow Logs (`REJECT` traffic -> `/aws/vpc/shaadisetu-prod-flow-logs`, 7-day retention).
- `database.tf` — encrypted RDS PostgreSQL 16 (`shaadisetu-prod-postgres`, `20 GB gp3`, `rds.force_ssl=1`, 7-day automated backups, PostgreSQL log export), AWS Secrets Manager (`shaadisetu/prod/db-credentials` storing credentials + `postgresql+psycopg://...?sslmode=require` URL), and SSM Parameter Store (`/shaadisetu/prod/*`).
- `storage_cdn.tf` — private versioned S3 frontend bucket (`shaadisetu-prod-frontend-878833450078`) with CloudFront OAC policy, encrypted S3 backups bucket (`shaadisetu-prod-backups-878833450078`, 30-day expiration lifecycle), and CloudFront distribution (`E20FTG1P5IEZFR`) routing `/*`, `/api/*`, `/docs*`, and `/openapi.json`.
- `compute.tf` — ECR (`shaadisetu-prod-api`, scan-on-push, keep-5 lifecycle), ALB (`300s` WebSocket idle timeout, `403` fixed-response unless `X-Origin-Verify` matches), least-privilege ECS Execution & Task IAM roles, CloudWatch Log Group (`/ecs/shaadisetu-prod-api`), ECS Cluster (`FARGATE` + `FARGATE_SPOT`), ARM64 Task Definition, and ECS Service with deployment circuit breaker & rollback.
- `observability.tf` — SNS topic (`shaadisetu-prod-alerts`) + email subscription, 5 CloudWatch alarms (ALB 5xx, ALB unhealthy targets, ECS high CPU, RDS high CPU, RDS low storage), CloudWatch dashboard (`shaadisetu-prod-overview`), AWS Budgets (`shaadisetu-prod-credit-guard` at `60%`/`80%`/`95%` of `$25`), and GitHub Actions OIDC provider + deploy role (`shaadisetu-prod-github-deploy-role`).

### Operations Scripts & CI/CD
- `infra/scripts/deploy.sh` — bootstraps ECR, builds/pushes `linux/arm64` Docker image, runs full Terraform apply, builds `frontend/dist`, syncs S3, invalidates CloudFront, waits for ECS stability, and probes `/api/v1/health`.
- `infra/scripts/pause.sh` & `infra/scripts/resume.sh` — scales ECS to `0`/`1` and stops/starts RDS PostgreSQL to conserve credits between demos.
- `infra/scripts/backup_rds.sh` — triggers a verified manual RDS snapshot and archives snapshot metadata JSON to S3.
- `infra/scripts/destroy.sh` — tears down all Terraform-managed AWS resources after judging.
- `.github/workflows/ci.yml` — runs Python 3.11 `pytest` + `alembic check`, Node 22 `vitest run` + `tsc -b && vite build`, and `docker build`.
- `.github/workflows/deploy.yml` — GitHub OIDC deployment workflow on pushes to `main` or manual dispatch.

---

## 4. Verification & Live Deployment Results

### Automated Checks
- **Backend `pytest -q`:** **93 passed** (including all Phase 1–6 suites plus 3 new Phase 7 tests in `tests/test_prod_readiness_phase7.py`).
- **Frontend `vitest run` + `tsc -b && vite build`:** **32 passed** across 5 test files; production build succeeded cleanly (`54 modules`, `dist/assets/index-DJF5MLSK.js` `306.53 kB`).
- **Terraform (`terraform validate`):** `Success! The configuration is valid.` (`0` warnings).
- **Container Build & Smoke Check:** Built `linux/arm64` image with `ortools-9.15.6755`, `psycopg-3.3.10`, `sqlalchemy-2.1.10`, and `alembic-1.20.1`; container `/api/v1/health` returned `200 OK`.

### Live AWS Deployment (`ap-south-1`)
- **`deploy.sh` Result:** `Apply complete! Resources: 72 added, 0 changed, 0 destroyed.`
- **Public URL:** `https://d3lbf68ocm7e2v.cloudfront.net`
- **Verified Live Checks:**
  - `GET /` → `HTTP/2 200` (Amazon S3 + CloudFront OAC, `strict-transport-security`, `x-content-type-options: nosniff`, `x-frame-options: SAMEORIGIN`)
  - `GET /api/v1/health` → `HTTP/2 200` (`"status": "ok"`, `"environment": "prod"`, `"storage_backend": "postgres"`, `"database_ready": true`, `"alembic_revision": "0002_auth_and_collaboration"`, `"auth_enabled": true`, `"python_version": "3.11.18"`)
  - `GET /api/v1/auth/me` → `HTTP/2 401` (`{"detail":"Authentication required."}` with `X-Request-ID`)
  - `GET /docs` → `200`
- **Current Runtime State:** Compute & DB paused after verification (`bash infra/scripts/pause.sh`: ECS `desired=0, running=0`, RDS `stopping`/`stopped`) to save credits until next demo.

---

## 5. `ap-south-1` Cost Estimate & Operations Runbook

Measured from AWS Pricing API (`ap-south-1` On-Demand rates):
- **Active 24/7:** `~$1.90–$2.00/day` without Free Tier (~12–13 days on `$25`), or `~$1.20–$1.35/day` if RDS `db.t4g.micro` 12-month Free Tier is active (~18–21 days on `$25`):
  - ALB (`$0.0239/hr` ≈ `$0.58/day`) + 2 ALB Public IPv4 (`$0.24/day`)
  - RDS `db.t4g.micro` (`$0.0210/hr` = `$0.50/day`) + `20 GB gp3` (`$0.131/GB-mo` = `$0.09/day`)
  - ECS Fargate ARM64 `0.5 vCPU / 1 GB` (`$0.014525/hr` = `$0.35/day`) + 1 ECS Public IPv4 (`$0.12/day`)
  - Secrets Manager (`$0.40/mo`), CloudWatch, S3, ECR, CloudFront, SNS, Budgets (`~$0.02–0.05/day`)
- **Paused (`pause.sh`):** Cuts ECS + ECS IP + RDS instance (`-$0.97/day`), leaving ALB + 2 IPs + RDS storage + Secrets Manager (`~$0.83–$0.92/day`). *(Note: stopped RDS auto-restarts after 7 days per AWS policy.)*
- **Destroyed (`destroy.sh`):** **`$0.00/day`**.

### Operational Commands
```bash
source scripts/env.sh

# Full deploy / update
bash infra/scripts/deploy.sh

# Pause / Resume compute & RDS between judging sessions
bash infra/scripts/pause.sh
bash infra/scripts/resume.sh

# Manual RDS snapshot + S3 metadata export
bash infra/scripts/backup_rds.sh

# Full teardown ($0/day after hackathon)
bash infra/scripts/destroy.sh
```

### GitHub Actions CI/CD Configuration (Optional)
To enable `.github/workflows/deploy.yml` on pushes to `main`:
- **Secret:** `AWS_DEPLOY_ROLE_ARN` = `arn:aws:iam::878833450078:role/shaadisetu-prod-github-deploy-role`
- **Repository Variables:**
  - `ECR_REPOSITORY` = `shaadisetu-prod-api`
  - `ECS_TASK_FAMILY` = `shaadisetu-prod-api`
  - `ECS_CLUSTER` = `shaadisetu-prod-cluster`
  - `ECS_SERVICE` = `shaadisetu-prod-api-svc`
  - `S3_FRONTEND_BUCKET` = `shaadisetu-prod-frontend-878833450078`
  - `CLOUDFRONT_DISTRIBUTION_ID` = `E20FTG1P5IEZFR`
