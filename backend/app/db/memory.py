"""In-memory implementation of EventRepository for local dev and unit tests."""

import base64
from collections import defaultdict
from threading import RLock
from typing import Optional, TypeVar

from app.db.base import EventRepository
from app.models.domain import (
    Event,
    EventWorkspace,
    Guest,
    GuestConflict,
    GuestFilter,
    PageResult,
    SeatAssignment,
    SeatingPlan,
    VenueLayoutSnapshot,
    VenueTable,
)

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

    # --- Events ---
    def create_event(self, event: Event) -> Event:
        with self._lock:
            if event.event_id in self._events:
                raise ValueError(f"Event '{event.event_id}' already exists")
            stored = event.model_copy(deep=True)
            self._events[event.event_id] = stored
            return stored.model_copy(deep=True)

    def get_event(self, event_id: str) -> Optional[Event]:
        with self._lock:
            event = self._events.get(event_id)
            return event.model_copy(deep=True) if event else None

    def update_event(self, event: Event) -> Event:
        with self._lock:
            if event.event_id not in self._events:
                raise KeyError(f"Event '{event.event_id}' not found")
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
            self._guests[event_id] = bucket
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
            return True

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
    ) -> SeatingPlan:
        with self._lock:
            if plan.event_id not in self._events:
                raise KeyError(f"Event '{plan.event_id}' not found")
            stored_plan = plan.model_copy(deep=True)
            stored_plan.assignment_count = len(assignments)
            self._plans[plan.event_id][plan.plan_id] = stored_plan

            bucket: dict[str, SeatAssignment] = {}
            for assignment in assignments:
                if assignment.event_id != plan.event_id or assignment.plan_id != plan.plan_id:
                    raise ValueError(
                        f"Assignment for guest '{assignment.guest_id}' does not match "
                        f"event '{plan.event_id}' / plan '{plan.plan_id}'"
                    )
                bucket[assignment.guest_id] = assignment.model_copy(deep=True)
            self._assignments[(plan.event_id, plan.plan_id)] = bucket
            return stored_plan.model_copy(deep=True)

    def get_plan(self, event_id: str, plan_id: str) -> Optional[SeatingPlan]:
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
