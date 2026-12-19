"""In-memory implementation of EventRepository for local dev and unit tests."""

import base64
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
import copy
from datetime import datetime
from threading import RLock
from typing import Optional, TypeVar

from app.db.base import EventRepository
from app.models.domain import (
    AuditLogEntry,
    Event,
    EventInvitation,
    EventMember,
    EventRole,
    EventWorkspace,
    Guest,
    GuestConflict,
    GuestFilter,
    InvitationStatus,
    PageResult,
    SeatAssignment,
    SeatingPlan,
    User,
    UserSession,
    VenueLayoutSnapshot,
    VenueTable,
)
from app.services.exceptions import ConcurrencyConflictError, ConflictError

T = TypeVar("T")


def _encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(str(offset).encode("ascii")).decode("ascii")


def _decode_cursor(cursor: Optional[str]) -> int:
    if cursor is None:
        return 0
    try:
        offset = int(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("ascii"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError(f"Invalid pagination cursor: {cursor}") from exc
    if offset < 0:
        raise ValueError(f"Invalid negative pagination cursor: {cursor}")
    return offset


def _paginate(items: list[T], *, limit: int, cursor: Optional[str]) -> PageResult[T]:
    if limit < 1:
        raise ValueError("limit must be >= 1")
    start = _decode_cursor(cursor)
    end = start + limit
    page_items = items[start:end]
    next_cursor = _encode_cursor(end) if end < len(items) else None
    return PageResult(items=page_items, next_cursor=next_cursor, limit=limit)


def _matches_guest_filter(guest: Guest, gf: Optional[GuestFilter]) -> bool:
    if gf is None:
        return True
    if gf.search:
        needle = gf.search.lower()
        haystack = f"{guest.name} {guest.group_id} {guest.meal_tag or ''} {guest.notes or ''}".lower()
        if needle not in haystack:
            return False
    if gf.group_id and guest.group_id.lower() != gf.group_id.lower():
        return False
    if gf.rsvp_status is not None and guest.rsvp_status != gf.rsvp_status:
        return False
    if gf.side is not None and guest.side != gf.side:
        return False
    if gf.is_elderly is not None and guest.is_elderly != gf.is_elderly:
        return False
    if gf.needs_wheelchair is not None and guest.needs_wheelchair != gf.needs_wheelchair:
        return False
    if gf.meal_tag and (guest.meal_tag or "").lower() != gf.meal_tag.lower():
        return False
    return True


class InMemoryRepository(EventRepository):
    """Thread-safe in-memory store mirroring single-table DynamoDB keys and pagination."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._events: dict[str, Event] = {}
        self._tables: dict[str, dict[str, VenueTable]] = defaultdict(dict)
        self._guests: dict[str, dict[str, Guest]] = defaultdict(dict)
        self._conflicts: dict[str, dict[str, GuestConflict]] = defaultdict(dict)
        self._plans: dict[str, dict[str, SeatingPlan]] = defaultdict(dict)
        # Keyed by (event_id, plan_id) -> {guest_id: SeatAssignment}
        self._assignments: dict[tuple[str, str], dict[str, SeatAssignment]] = defaultdict(dict)
        self._layout_snapshots: dict[str, dict[str, VenueLayoutSnapshot]] = defaultdict(dict)
        self._audit_logs: dict[str, list[AuditLogEntry]] = defaultdict(list)
        self._users: dict[str, User] = {}
        self._user_hashes: dict[str, str] = {}
        self._sessions: dict[str, UserSession] = {}
        self._members: dict[str, dict[str, EventMember]] = defaultdict(dict)
        self._invitations: dict[str, EventInvitation] = {}
        self._invitation_tokens: dict[str, str] = {}
        self._tx_depth = 0

    # --- Transaction & Health ---
    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock:
            snapshot = None
            if self._tx_depth == 0:
                snapshot = (
                    copy.deepcopy(self._events),
                    copy.deepcopy(self._tables),
                    copy.deepcopy(self._guests),
                    copy.deepcopy(self._conflicts),
                    copy.deepcopy(self._plans),
                    copy.deepcopy(self._assignments),
                    copy.deepcopy(self._layout_snapshots),
                    copy.deepcopy(self._audit_logs),
                    copy.deepcopy(self._users),
                    copy.deepcopy(self._user_hashes),
                    copy.deepcopy(self._sessions),
                    copy.deepcopy(self._members),
                    copy.deepcopy(self._invitations),
                    copy.deepcopy(self._invitation_tokens),
                )
            self._tx_depth += 1
            try:
                yield
            except Exception:
                if snapshot is not None:
                    (
                        self._events,
                        self._tables,
                        self._guests,
                        self._conflicts,
                        self._plans,
                        self._assignments,
                        self._layout_snapshots,
                        self._audit_logs,
                        self._users,
                        self._user_hashes,
                        self._sessions,
                        self._members,
                        self._invitations,
                        self._invitation_tokens,
                    ) = snapshot
                raise
            finally:
                self._tx_depth -= 1

    def ping(self) -> bool:
        return True

    # --- Events ---
    def create_event(self, event: Event) -> Event:
        with self._lock:
            if event.event_id in self._events:
                raise ValueError(f"Event '{event.event_id}' already exists")
            stored = event.model_copy(deep=True)
            self._events[event.event_id] = stored
            return stored.model_copy(deep=True)

    def get_event(self, event_id: str, *, for_update: bool = False) -> Optional[Event]:
        with self._lock:
            event = self._events.get(event_id)
            return event.model_copy(deep=True) if event else None

    def update_event(
        self, event: Event, *, expected_version: Optional[int] = None
    ) -> Event:
        with self._lock:
            existing = self._events.get(event.event_id)
            if existing is None:
                raise KeyError(f"Event '{event.event_id}' not found")
            if expected_version is not None and existing.version != expected_version:
                raise ConcurrencyConflictError(
                    f"Event '{event.event_id}' was modified concurrently "
                    f"(expected version {expected_version}, current version {existing.version})."
                )
            stored = event.model_copy(deep=True)
            self._events[event.event_id] = stored
            return stored.model_copy(deep=True)

    def list_events(
        self, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[Event]:
        with self._lock:
            ordered = [
                e.model_copy(deep=True)
                for e in sorted(self._events.values(), key=lambda x: (x.created_at, x.event_id))
            ]
            return _paginate(ordered, limit=limit, cursor=cursor)

    # --- Tables ---
    def put_tables(
        self, event_id: str, tables: list[VenueTable], *, replace: bool = False
    ) -> list[VenueTable]:
        with self._lock:
            if event_id not in self._events:
                raise KeyError(f"Event '{event_id}' not found")
            event_tables = {} if replace else dict(self._tables[event_id])
            for table in tables:
                if table.event_id != event_id:
                    raise ValueError(
                        f"Table '{table.table_id}' event_id '{table.event_id}' != '{event_id}'"
                    )
                event_tables[table.table_id] = table.model_copy(deep=True)
            self._tables[event_id] = event_tables
            return [t.model_copy(deep=True) for t in tables]

    def upsert_table(self, table: VenueTable) -> VenueTable:
        with self._lock:
            if table.event_id not in self._events:
                raise KeyError(f"Event '{table.event_id}' not found")
            stored = table.model_copy(deep=True)
            self._tables[table.event_id][table.table_id] = stored
            return stored.model_copy(deep=True)

    def get_table(self, event_id: str, table_id: str) -> Optional[VenueTable]:
        with self._lock:
            table = self._tables.get(event_id, {}).get(table_id)
            return table.model_copy(deep=True) if table else None

    def delete_table(self, event_id: str, table_id: str) -> bool:
        with self._lock:
            tables = self._tables.get(event_id)
            if not tables or table_id not in tables:
                return False
            del tables[table_id]
            return True

    def list_tables(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[VenueTable]:
        with self._lock:
            ordered = [
                t.model_copy(deep=True)
                for t in sorted(
                    self._tables.get(event_id, {}).values(),
                    key=lambda x: (x.label, x.table_id),
                )
            ]
            return _paginate(ordered, limit=limit, cursor=cursor)

    # --- Guests ---
    def upsert_guest(self, guest: Guest) -> Guest:
        with self._lock:
            if guest.event_id not in self._events:
                raise KeyError(f"Event '{guest.event_id}' not found")
            stored = guest.model_copy(deep=True)
            self._guests[guest.event_id][guest.guest_id] = stored
            return stored.model_copy(deep=True)

    def replace_guests(self, event_id: str, guests: list[Guest]) -> list[Guest]:
        with self._lock:
            if event_id not in self._events:
                raise KeyError(f"Event '{event_id}' not found")
            bucket: dict[str, Guest] = {}
            for guest in guests:
                if guest.event_id != event_id:
                    raise ValueError(
                        f"Guest '{guest.guest_id}' event_id '{guest.event_id}' != '{event_id}'"
                    )
                bucket[guest.guest_id] = guest.model_copy(deep=True)
            removed_ids = set(self._guests[event_id].keys()) - set(bucket.keys())
            self._guests[event_id] = bucket
            if removed_ids:
                for gid in removed_ids:
                    self._cascade_delete_guest_refs(event_id, gid)
            return [g.model_copy(deep=True) for g in guests]

    def get_guest(self, event_id: str, guest_id: str) -> Optional[Guest]:
        with self._lock:
            guest = self._guests.get(event_id, {}).get(guest_id)
            return guest.model_copy(deep=True) if guest else None

    def delete_guest(self, event_id: str, guest_id: str) -> bool:
        with self._lock:
            guests = self._guests.get(event_id)
            if not guests or guest_id not in guests:
                return False
            del guests[guest_id]
            self._cascade_delete_guest_refs(event_id, guest_id)
            return True

    def _cascade_delete_guest_refs(self, event_id: str, guest_id: str) -> None:
        conflicts = self._conflicts.get(event_id)
        if conflicts:
            stale_conflicts = [
                cid
                for cid, c in conflicts.items()
                if c.guest_a_id == guest_id or c.guest_b_id == guest_id
            ]
            for cid in stale_conflicts:
                del conflicts[cid]
        for (ev_id, plan_id), assignments in self._assignments.items():
            if ev_id == event_id and guest_id in assignments:
                del assignments[guest_id]
                plan = self._plans.get(event_id, {}).get(plan_id)
                if plan is not None:
                    plan.assignment_count = len(assignments)

    def list_guests(
        self,
        event_id: str,
        *,
        limit: int = 100,
        cursor: Optional[str] = None,
        guest_filter: Optional[GuestFilter] = None,
    ) -> PageResult[Guest]:
        with self._lock:
            ordered = [
                g.model_copy(deep=True)
                for g in sorted(
                    self._guests.get(event_id, {}).values(),
                    key=lambda x: (x.name.lower(), x.guest_id),
                )
                if _matches_guest_filter(g, guest_filter)
            ]
            return _paginate(ordered, limit=limit, cursor=cursor)

    # --- Conflicts ---
    def upsert_conflict(self, conflict: GuestConflict) -> GuestConflict:
        with self._lock:
            if conflict.event_id not in self._events:
                raise KeyError(f"Event '{conflict.event_id}' not found")
            stored = conflict.model_copy(deep=True)
            self._conflicts[conflict.event_id][conflict.conflict_id] = stored
            return stored.model_copy(deep=True)

    def replace_conflicts(
        self, event_id: str, conflicts: list[GuestConflict]
    ) -> list[GuestConflict]:
        with self._lock:
            if event_id not in self._events:
                raise KeyError(f"Event '{event_id}' not found")
            bucket: dict[str, GuestConflict] = {}
            for conflict in conflicts:
                if conflict.event_id != event_id:
                    raise ValueError(
                        f"Conflict '{conflict.conflict_id}' event_id '{conflict.event_id}' != '{event_id}'"
                    )
                bucket[conflict.conflict_id] = conflict.model_copy(deep=True)
            self._conflicts[event_id] = bucket
            return [c.model_copy(deep=True) for c in conflicts]

    def get_conflict(self, event_id: str, conflict_id: str) -> Optional[GuestConflict]:
        with self._lock:
            conflict = self._conflicts.get(event_id, {}).get(conflict_id)
            return conflict.model_copy(deep=True) if conflict else None

    def find_conflict_by_pair(
        self, event_id: str, guest_a_id: str, guest_b_id: str
    ) -> Optional[GuestConflict]:
        low, high = (guest_a_id, guest_b_id) if guest_a_id <= guest_b_id else (guest_b_id, guest_a_id)
        with self._lock:
            for conflict in self._conflicts.get(event_id, {}).values():
                if conflict.guest_a_id == low and conflict.guest_b_id == high:
                    return conflict.model_copy(deep=True)
            return None

    def delete_conflict(self, event_id: str, conflict_id: str) -> bool:
        with self._lock:
            conflicts = self._conflicts.get(event_id)
            if not conflicts or conflict_id not in conflicts:
                return False
            del conflicts[conflict_id]
            return True

    def delete_conflicts_for_guest(self, event_id: str, guest_id: str) -> int:
        with self._lock:
            conflicts = self._conflicts.get(event_id)
            if not conflicts:
                return 0
            to_delete = [
                cid
                for cid, c in conflicts.items()
                if c.guest_a_id == guest_id or c.guest_b_id == guest_id
            ]
            for cid in to_delete:
                del conflicts[cid]
            return len(to_delete)

    def list_conflicts(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[GuestConflict]:
        with self._lock:
            ordered = [
                c.model_copy(deep=True)
                for c in sorted(
                    self._conflicts.get(event_id, {}).values(),
                    key=lambda x: (x.guest_a_id, x.guest_b_id, x.conflict_id),
                )
            ]
            return _paginate(ordered, limit=limit, cursor=cursor)

    # --- Plans & Individual Seat Assignments ---
    def save_plan_and_assignments(
        self,
        plan: SeatingPlan,
        assignments: list[SeatAssignment],
        *,
        expected_revision: Optional[int] = None,
    ) -> SeatingPlan:
        with self._lock:
            if plan.event_id not in self._events:
                raise KeyError(f"Event '{plan.event_id}' not found")
            existing = self._plans.get(plan.event_id, {}).get(plan.plan_id)
            if existing is not None and expected_revision is not None and existing.revision != expected_revision:
                raise ConcurrencyConflictError(
                    f"Plan '{plan.plan_id}' was modified concurrently "
                    f"(expected revision {expected_revision}, current revision {existing.revision})."
                )
            for other in self._plans.get(plan.event_id, {}).values():
                if other.plan_id != plan.plan_id and other.version == plan.version:
                    raise ConcurrencyConflictError(
                        f"Plan version {plan.version} already exists for event '{plan.event_id}'."
                    )
            stored_plan = plan.model_copy(deep=True)
            stored_plan.assignment_count = len(assignments)
            self._plans[plan.event_id][plan.plan_id] = stored_plan

            bucket: dict[str, SeatAssignment] = {}
            seen_chairs: set[tuple[str, int]] = set()
            for assignment in assignments:
                if assignment.event_id != plan.event_id or assignment.plan_id != plan.plan_id:
                    raise ValueError(
                        f"Assignment for guest '{assignment.guest_id}' does not match "
                        f"event '{plan.event_id}' / plan '{plan.plan_id}'"
                    )
                chair = (assignment.table_id, assignment.seat_index)
                if chair in seen_chairs:
                    raise ValueError(
                        f"Duplicate chair assignment at table '{assignment.table_id}' seat {assignment.seat_index}"
                    )
                seen_chairs.add(chair)
                bucket[assignment.guest_id] = assignment.model_copy(deep=True)
            self._assignments[(plan.event_id, plan.plan_id)] = bucket
            return stored_plan.model_copy(deep=True)

    def get_plan(
        self, event_id: str, plan_id: str, *, for_update: bool = False
    ) -> Optional[SeatingPlan]:
        with self._lock:
            plan = self._plans.get(event_id, {}).get(plan_id)
            return plan.model_copy(deep=True) if plan else None

    def list_plans(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[SeatingPlan]:
        with self._lock:
            ordered = [
                p.model_copy(deep=True)
                for p in sorted(
                    self._plans.get(event_id, {}).values(),
                    key=lambda x: (x.version, x.plan_id),
                )
            ]
            return _paginate(ordered, limit=limit, cursor=cursor)

    def list_plan_assignments(
        self,
        event_id: str,
        plan_id: str,
        *,
        limit: int = 100,
        cursor: Optional[str] = None,
    ) -> PageResult[SeatAssignment]:
        with self._lock:
            ordered = [
                a.model_copy(deep=True)
                for a in sorted(
                    self._assignments.get((event_id, plan_id), {}).values(),
                    key=lambda x: x.guest_id,
                )
            ]
            return _paginate(ordered, limit=limit, cursor=cursor)

    def get_assignment(
        self, event_id: str, plan_id: str, guest_id: str
    ) -> Optional[SeatAssignment]:
        with self._lock:
            assignment = self._assignments.get((event_id, plan_id), {}).get(guest_id)
            return assignment.model_copy(deep=True) if assignment else None

    def upsert_assignment(self, assignment: SeatAssignment) -> SeatAssignment:
        with self._lock:
            plan = self._plans.get(assignment.event_id, {}).get(assignment.plan_id)
            if plan is None:
                raise KeyError(
                    f"Plan '{assignment.plan_id}' not found for event '{assignment.event_id}'"
                )
            bucket = self._assignments[(assignment.event_id, assignment.plan_id)]
            stored = assignment.model_copy(deep=True)
            bucket[assignment.guest_id] = stored
            plan.assignment_count = len(bucket)
            return stored.model_copy(deep=True)

    def delete_plan_assignments_for_table(
        self, event_id: str, table_id: str
    ) -> dict[str, int]:
        """Drop every seat assignment at ``table_id``; return removed counts per plan."""
        removed: dict[str, int] = {}
        with self._lock:
            for (ev_id, plan_id), bucket in self._assignments.items():
                if ev_id != event_id:
                    continue
                stale = [gid for gid, a in bucket.items() if a.table_id == table_id]
                if not stale:
                    continue
                for gid in stale:
                    del bucket[gid]
                removed[plan_id] = len(stale)
                plan = self._plans.get(event_id, {}).get(plan_id)
                if plan is not None:
                    plan.assignment_count = len(bucket)
        return removed

    def recount_plan_assignments(self, event_id: str) -> None:
        with self._lock:
            for plan_id, plan in self._plans.get(event_id, {}).items():
                plan.assignment_count = len(self._assignments.get((event_id, plan_id), {}))

    # --- Venue Layout Snapshots ---
    def save_layout_snapshot(self, snapshot: VenueLayoutSnapshot) -> VenueLayoutSnapshot:
        with self._lock:
            if snapshot.event_id not in self._events:
                raise KeyError(f"Event '{snapshot.event_id}' not found")
            stored = snapshot.model_copy(deep=True)
            self._layout_snapshots[snapshot.event_id][snapshot.snapshot_id] = stored
            return stored.model_copy(deep=True)

    def get_layout_snapshot(
        self, event_id: str, snapshot_id: str
    ) -> Optional[VenueLayoutSnapshot]:
        with self._lock:
            snapshot = self._layout_snapshots.get(event_id, {}).get(snapshot_id)
            return snapshot.model_copy(deep=True) if snapshot else None

    def list_layout_snapshots(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[VenueLayoutSnapshot]:
        with self._lock:
            ordered = [
                s.model_copy(deep=True)
                for s in sorted(
                    self._layout_snapshots.get(event_id, {}).values(),
                    key=lambda x: (x.created_at, x.snapshot_id),
                    reverse=True,
                )
            ]
            return _paginate(ordered, limit=limit, cursor=cursor)

    def delete_layout_snapshot(self, event_id: str, snapshot_id: str) -> bool:
        with self._lock:
            snapshots = self._layout_snapshots.get(event_id)
            if not snapshots or snapshot_id not in snapshots:
                return False
            del snapshots[snapshot_id]
            return True

    # --- Audit History ---
    def record_audit_log(self, entry: AuditLogEntry) -> AuditLogEntry:
        with self._lock:
            if entry.event_id not in self._events:
                raise KeyError(f"Event '{entry.event_id}' not found")
            stored = entry.model_copy(deep=True)
            self._audit_logs[entry.event_id].append(stored)
            return stored.model_copy(deep=True)

    def list_audit_logs(
        self,
        event_id: str,
        *,
        limit: int = 100,
        cursor: Optional[str] = None,
        entity_type: Optional[str] = None,
        action: Optional[str] = None,
    ) -> PageResult[AuditLogEntry]:
        with self._lock:
            filtered = [
                e.model_copy(deep=True)
                for e in self._audit_logs.get(event_id, [])
                if (entity_type is None or e.entity_type == entity_type)
                and (action is None or e.action == action)
            ]
            ordered = sorted(
                filtered, key=lambda x: (x.created_at, x.audit_id), reverse=True
            )
            return _paginate(ordered, limit=limit, cursor=cursor)

    # --- Users & Sessions ---
    def create_user(self, user: User, password_hash: str) -> User:
        with self._lock:
            email_lower = user.email.lower()
            for existing in self._users.values():
                if existing.email.lower() == email_lower:
                    raise ConflictError(f"An account with email '{user.email}' already exists.")
            stored = user.model_copy(deep=True)
            self._users[stored.user_id] = stored
            self._user_hashes[stored.user_id] = password_hash
            return stored.model_copy(deep=True)

    def get_user(self, user_id: str) -> Optional[User]:
        with self._lock:
            u = self._users.get(user_id)
            return u.model_copy(deep=True) if u else None

    def get_user_by_email_with_hash(self, email: str) -> Optional[tuple[User, str]]:
        needle = email.strip().lower()
        with self._lock:
            for u in self._users.values():
                if u.email.lower() == needle:
                    return u.model_copy(deep=True), self._user_hashes[u.user_id]
            return None

    def create_session(self, session_record: UserSession) -> UserSession:
        with self._lock:
            stored = session_record.model_copy(deep=True)
            self._sessions[stored.token_hash] = stored
            return stored.model_copy(deep=True)

    def get_active_session(
        self, token_hash: str, *, now: datetime
    ) -> Optional[tuple[UserSession, User]]:
        with self._lock:
            sess = self._sessions.get(token_hash)
            if sess is None or sess.revoked_at is not None or sess.expires_at <= now:
                return None
            user = self._users.get(sess.user_id)
            if user is None or not user.is_active:
                return None
            return sess.model_copy(deep=True), user.model_copy(deep=True)

    def revoke_session(self, token_hash: str, *, revoked_at: datetime) -> bool:
        with self._lock:
            sess = self._sessions.get(token_hash)
            if sess is None or sess.revoked_at is not None:
                return False
            sess.revoked_at = revoked_at
            return True

    def revoke_user_sessions(self, user_id: str, *, revoked_at: datetime) -> int:
        with self._lock:
            count = 0
            for sess in self._sessions.values():
                if sess.user_id == user_id and sess.revoked_at is None:
                    sess.revoked_at = revoked_at
                    count += 1
            return count

    # --- Event Membership & Invitations ---
    def list_events_for_user(
        self, user_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[tuple[Event, EventRole]]:
        with self._lock:
            pairs: list[tuple[Event, EventRole]] = []
            for event in sorted(
                self._events.values(), key=lambda x: (x.created_at, x.event_id)
            ):
                member = self._members.get(event.event_id, {}).get(user_id)
                if member is not None:
                    pairs.append((event.model_copy(deep=True), member.role))
            return _paginate(pairs, limit=limit, cursor=cursor)

    def upsert_event_member(self, member: EventMember) -> EventMember:
        with self._lock:
            if member.event_id not in self._events:
                raise KeyError(f"Event '{member.event_id}' not found")
            user = self._users.get(member.user_id)
            stored = member.model_copy(
                update={
                    "email": user.email if user else member.email,
                    "display_name": user.display_name if user else member.display_name,
                },
                deep=True,
            )
            self._members[member.event_id][member.user_id] = stored
            return stored.model_copy(deep=True)

    def get_event_member(self, event_id: str, user_id: str) -> Optional[EventMember]:
        with self._lock:
            m = self._members.get(event_id, {}).get(user_id)
            if m is None:
                return None
            u = self._users.get(user_id)
            return m.model_copy(
                update={
                    "email": u.email if u else m.email,
                    "display_name": u.display_name if u else m.display_name,
                },
                deep=True,
            )

    def list_event_members(self, event_id: str) -> list[EventMember]:
        with self._lock:
            items = []
            for m in self._members.get(event_id, {}).values():
                u = self._users.get(m.user_id)
                items.append(
                    m.model_copy(
                        update={
                            "email": u.email if u else m.email,
                            "display_name": u.display_name if u else m.display_name,
                        },
                        deep=True,
                    )
                )
            return sorted(items, key=lambda x: (x.joined_at, (x.email or "").lower()))

    def delete_event_member(self, event_id: str, user_id: str) -> bool:
        with self._lock:
            bucket = self._members.get(event_id)
            if not bucket or user_id not in bucket:
                return False
            del bucket[user_id]
            return True

    def _hydrate_invitation(self, inv: EventInvitation) -> EventInvitation:
        ev = self._events.get(inv.event_id)
        inviter = self._users.get(inv.invited_by_user_id)
        return inv.model_copy(
            update={
                "event_name": ev.name if ev else inv.event_name,
                "invited_by_name": inviter.display_name if inviter else inv.invited_by_name,
            },
            deep=True,
        )

    def create_invitation(
        self, invitation: EventInvitation, token_hash: str
    ) -> EventInvitation:
        with self._lock:
            if invitation.event_id not in self._events:
                raise KeyError(f"Event '{invitation.event_id}' not found")
            stored = invitation.model_copy(deep=True)
            self._invitations[stored.invitation_id] = stored
            self._invitation_tokens[token_hash] = stored.invitation_id
            return self._hydrate_invitation(stored)

    def get_invitation(
        self, event_id: str, invitation_id: str
    ) -> Optional[EventInvitation]:
        with self._lock:
            inv = self._invitations.get(invitation_id)
            if inv is None or inv.event_id != event_id:
                return None
            return self._hydrate_invitation(inv)

    def get_invitation_by_token_hash(
        self, token_hash: str, *, for_update: bool = False
    ) -> Optional[EventInvitation]:
        with self._lock:
            inv_id = self._invitation_tokens.get(token_hash)
            if inv_id is None:
                return None
            inv = self._invitations.get(inv_id)
            return self._hydrate_invitation(inv) if inv else None

    def update_invitation(self, invitation: EventInvitation) -> EventInvitation:
        with self._lock:
            if invitation.invitation_id not in self._invitations:
                raise KeyError(f"Invitation '{invitation.invitation_id}' not found")
            stored = invitation.model_copy(deep=True)
            self._invitations[stored.invitation_id] = stored
            return self._hydrate_invitation(stored)

    def list_event_invitations(self, event_id: str) -> list[EventInvitation]:
        with self._lock:
            items = [
                self._hydrate_invitation(i)
                for i in self._invitations.values()
                if i.event_id == event_id
            ]
            return sorted(items, key=lambda x: x.created_at, reverse=True)

    def list_pending_invitations_for_email(
        self, email: str, *, now: datetime
    ) -> list[EventInvitation]:
        needle = email.strip().lower()
        with self._lock:
            items = [
                self._hydrate_invitation(i)
                for i in self._invitations.values()
                if i.email.lower() == needle
                and i.status == InvitationStatus.PENDING
                and i.expires_at > now
            ]
            return sorted(items, key=lambda x: x.created_at, reverse=True)

    # --- Aggregated Workspace ---
    def get_event_workspace(self, event_id: str) -> Optional[EventWorkspace]:
        with self._lock:
            event = self.get_event(event_id)
            if event is None:
                return None

            tables = self._collect_all(
                lambda c: self.list_tables(event_id, limit=500, cursor=c)
            )
            guests = self._collect_all(
                lambda c: self.list_guests(event_id, limit=500, cursor=c)
            )
            conflicts = self._collect_all(
                lambda c: self.list_conflicts(event_id, limit=500, cursor=c)
            )

            active_plan: Optional[SeatingPlan] = None
            active_assignments: list[SeatAssignment] = []
            if event.active_plan_id:
                active_plan = self.get_plan(event_id, event.active_plan_id)
                if active_plan:
                    active_assignments = self._collect_all(
                        lambda c: self.list_plan_assignments(
                            event_id, active_plan.plan_id, limit=500, cursor=c
                        )
                    )

            return EventWorkspace(
                event=event,
                tables=tables,
                guests=guests,
                conflicts=conflicts,
                active_plan=active_plan,
                active_assignments=active_assignments,
            )

    @staticmethod
    def _collect_all(fetch_page) -> list:
        results = []
        cursor: Optional[str] = None
        while True:
            page = fetch_page(cursor)
            results.extend(page.items)
            if page.next_cursor is None:
                break
            cursor = page.next_cursor
        return results
