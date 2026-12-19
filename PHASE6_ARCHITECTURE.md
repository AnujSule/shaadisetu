# ShaadiSetu — Phase 6 Architecture: Auth, RBAC & Collaboration

This document summarizes **Phase 6 — Authentication, authorization and collaboration**, building on Phase 5 relational persistence (`0002_auth_and_collaboration`).

---

## 1. Security Model

- **Password hashing (`backend/app/services/security.py`):** Python stdlib memory-hard `hashlib.scrypt` (`n=16384, r=8, p=1, dklen=32`, 16-byte random salt per password), stored as `scrypt$16384$8$1$<salt_b64>$<hash_b64>` and verified in constant time with `hmac.compare_digest`. Unknown emails verify a dummy scrypt hash to reduce timing enumeration.
- **Sessions (`user_sessions`):** Cryptographically random opaque tokens (`secrets.token_urlsafe(32)`), stored **only as SHA-256 digests** (`token_hash`). Supports immediate server-side revocation on logout, expiry (`SHAADISETU_SESSION_TTL_HOURS`, default 168h), and both `Authorization: Bearer <token>` and `HttpOnly; SameSite=Lax` cookie (`shaadisetu_session`).
- **Fail-safe prod guard:** `Settings` defaults `auth_enabled=True` and forbids `auth_enabled=False` when `environment="prod"`.
- **Per-user demo isolation:** Authenticated `POST /api/v1/events/seed-demo` scopes the deterministic UUID by `user.user_id` and assigns the caller as `owner`, so multiple organizers can seed independent 400-guest demo events without colliding.

---

## 2. Database Migration (`0002_auth_and_collaboration`)

New normalized tables (zero drift vs. `backend/app/db/orm.py`, verified with `alembic check`):
- `users`: `user_id` PK, `email`, unique case-insensitive `email_lower`, `display_name`, `password_hash`, `is_active`, timestamps.
- `user_sessions`: `token_hash` PK, `user_id` FK (`CASCADE`), `user_agent`, `created_at`, `expires_at`, `last_seen_at`, `revoked_at`.
- `event_members`: PK `(event_id, user_id)`, `role` (`CHECK role IN ('owner','admin','planner','viewer')`), `invited_by_user_id` FK (`SET NULL`), `joined_at`.
- `event_invitations`: `invitation_id` PK, `event_id` FK, `email`/`email_lower`, `role`, unique SHA-256 `token_hash`, `status`, `expires_at`, `accepted_by_user_id`, `accepted_at`.
- Columns added: `events.owner_user_id` (`SET NULL`) and `audit_logs.actor_user_id` (`SET NULL`).

---

## 3. Role-Based Access Control (RBAC) Matrix

Enforced server-side via FastAPI dependencies (`require_event_viewer`, `require_event_planner`, `require_event_admin`, `require_event_owner` in `backend/app/api/v1/deps.py`):

| Capability | Non-member | Viewer | Planner | Admin | Owner |
| --- | :---: | :---: | :---: | :---: | :---: |
| Read event, tables, layout, snapshots, guests, conflicts, plans, compare, audit, members | `403` | ✓ | ✓ | ✓ | ✓ |
| Edit guests, conflicts, tables, floor-plan layout & snapshots | `403` | `403` | ✓ | ✓ | ✓ |
| Run optimizer, activate plans, move/assign/swap/unseat guests, lock/unlock seats | `403` | `403` | ✓ | ✓ | ✓ |
| Update event metadata (`PATCH /events/{id}`) | `403` | `403` | `403` | ✓ | ✓ |
| Invite/revoke/manage `planner` & `viewer` collaborators | `403` | `403` | `403` | ✓ | ✓ |
| Invite/revoke/promote/demote/remove `admin` collaborators | `403` | `403` | `403` | `403` | ✓ |
| Transfer event ownership (`POST /events/{id}/transfer-ownership`) | `403` | `403` | `403` | `403` | ✓ |
| Leave event (`DELETE /members/{self}`) | `403` | ✓ | ✓ | ✓ | Must transfer first |

---

## 4. Invitations, Audit Attribution & Concurrency

- **Invitations:** Raw invite tokens are returned once at `POST /events/{id}/invitations`, stored hashed in `event_invitations`, and checked for pending status, expiry, and **exact case-insensitive email match** upon acceptance (`POST /api/v1/auth/invitations/accept`).
- **Audit attribution:** Every mutation stores the authenticated user's formatted label (`"<display_name> (<email>)"`) in `audit_logs.actor` and UUID in `audit_logs.actor_user_id`.
- **Preventing silent overwrites:** The frontend passes `expected_version` (from `Event.version` / `VenueLayout.event_version`) on event and floor-plan saves, and `expected_revision` (from `SeatingPlan.revision`) on guest moves, chair assignments, and locks. Conflicting concurrent edits return `409 Conflict`.

---

## 5. Real-Time Collaboration Extension

- Authenticated WebSocket channel: `GET /api/v1/events/{event_id}/ws` (`4401` unauthorized, `4403` non-member/missing).
- `EventBroadcaster` (`backend/app/services/realtime.py`) publishes committed changes (`event.updated`, `table.updated`, `layout.saved`, `guest.updated`, `conflict.updated`, `plan.generated`, `plan.activated`, `assignment.updated`, `member.updated`) strictly **after** database transactions commit.
- `frontend/vite.config.ts` enables `ws: true` on `/api` proxying. The UI displays a live refresh banner when another collaborator modifies the open wedding.
