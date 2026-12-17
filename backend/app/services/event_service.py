"""Core wedding management services for events, tables, guests, and conflicts."""

from typing import Optional
import uuid

from app.db.base import EventRepository
from app.models.api import (
    ConflictCreateRequest,
    EventCreateRequest,
    EventSummaryStats,
    EventUpdateRequest,
    EventWorkspaceResponse,
    GuestCreateRequest,
    GuestUpdateRequest,
    TablesPutRequest,
    TableUpdateRequest,
)
from app.models.domain import (
    Event,
    Guest,
    GuestConflict,
    GuestFilter,
    PageResult,
    RsvpStatus,
    VenueTable,
)
from app.services.exceptions import ConflictError, DomainValidationError, NotFoundError


def compute_event_summary(
    tables: list[VenueTable],
    guests: list[Guest],
    conflicts: list[GuestConflict],
) -> EventSummaryStats:
    """Derive live summary counts from persisted tables, guests, and conflicts."""
    groups = {g.group_id for g in guests}
    return EventSummaryStats(
        total_guests=len(guests),
        confirmed_guests=sum(1 for g in guests if g.rsvp_status == RsvpStatus.CONFIRMED),
        pending_guests=sum(1 for g in guests if g.rsvp_status == RsvpStatus.PENDING),
        late_rsvp_guests=sum(1 for g in guests if g.rsvp_status == RsvpStatus.LATE_RSVP),
        declined_guests=sum(1 for g in guests if g.rsvp_status == RsvpStatus.DECLINED),
        elderly_guests=sum(1 for g in guests if g.is_elderly),
        wheelchair_guests=sum(1 for g in guests if g.needs_wheelchair),
        group_count=len(groups),
        total_tables=len(tables),
        total_capacity=sum(t.capacity for t in tables),
        accessible_tables=sum(1 for t in tables if t.is_wheelchair_accessible),
        accessible_capacity=sum(t.capacity for t in tables if t.is_wheelchair_accessible),
        conflict_count=len(conflicts),
    )


class EventService:
    """Application service orchestrating event, guest, venue, and conflict CRUD."""

    def __init__(self, repo: EventRepository) -> None:
        self._repo = repo

    def _require_event(self, event_id: str) -> Event:
        event = self._repo.get_event(event_id)
        if event is None:
            raise NotFoundError(f"Event '{event_id}' not found")
        return event

    # --- Events ---
    def create_event(self, payload: EventCreateRequest) -> Event:
        event = Event(
            event_id=str(uuid.uuid4()),
            name=payload.name,
            date=payload.date,
            venue_name=payload.venue_name,
            zones=payload.zones,
        )
        return self._repo.create_event(event)

    def list_events(self, *, limit: int = 100, cursor: Optional[str] = None) -> PageResult[Event]:
        try:
            return self._repo.list_events(limit=limit, cursor=cursor)
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

    def update_event(self, event_id: str, payload: EventUpdateRequest) -> Event:
        event = self._require_event(event_id)
        updates = payload.model_dump(exclude_unset=True)

        if "zones" in updates and updates["zones"] is not None:
            new_zone_ids = {z.zone_id for z in payload.zones or []}
            tables = self._collect_all(
                lambda c: self._repo.list_tables(event_id, limit=500, cursor=c)
            )
            orphaned = [
                t.label for t in tables if t.zone_id is not None and t.zone_id not in new_zone_ids
            ]
            if orphaned:
                raise DomainValidationError(
                    f"Cannot remove zones still referenced by tables: {', '.join(orphaned)}"
                )

        updated = event.model_copy(update=updates)
        return self._repo.update_event(updated)

    def get_workspace(self, event_id: str) -> EventWorkspaceResponse:
        workspace = self._repo.get_event_workspace(event_id)
        if workspace is None:
            raise NotFoundError(f"Event '{event_id}' not found")
        summary = compute_event_summary(
            workspace.tables, workspace.guests, workspace.conflicts
        )
        return EventWorkspaceResponse(
            event=workspace.event,
            tables=workspace.tables,
            guests=workspace.guests,
            conflicts=workspace.conflicts,
            summary=summary,
            active_plan=workspace.active_plan,
            active_assignments=workspace.active_assignments,
        )

    # --- Venue Tables ---
    def _validate_table_zone(self, event: Event, zone_id: Optional[str]) -> None:
        if zone_id is None:
            return
        if not event.zones:
            raise DomainValidationError(
                f"Table references zone_id '{zone_id}', but event has no venue zones defined"
            )
        valid_zones = {z.zone_id for z in event.zones}
        if zone_id not in valid_zones:
            raise DomainValidationError(
                f"Invalid zone_id '{zone_id}'; expected one of {sorted(valid_zones)}"
            )

    def put_tables(self, event_id: str, payload: TablesPutRequest) -> list[VenueTable]:
        event = self._require_event(event_id)

        tables: list[VenueTable] = []
        seen_ids: set[str] = set()
        seen_labels: set[str] = set()

        for item in payload.tables:
            self._validate_table_zone(event, item.zone_id)
            table_id = item.table_id or str(uuid.uuid4())
            if table_id in seen_ids:
                raise DomainValidationError(f"Duplicate table_id '{table_id}' in request")
            label_key = item.label.lower()
            if label_key in seen_labels:
                raise ConflictError(f"Duplicate table label '{item.label}' in request")
            seen_ids.add(table_id)
            seen_labels.add(label_key)

            tables.append(
                VenueTable(
                    table_id=table_id,
                    event_id=event_id,
                    label=item.label,
                    capacity=item.capacity,
                    shape=item.shape,
                    x=item.x,
                    y=item.y,
                    zone_id=item.zone_id,
                    is_wheelchair_accessible=item.is_wheelchair_accessible,
                    is_warm_comfort=item.is_warm_comfort,
                    away_from_draughts=item.away_from_draughts,
                    vip_priority=item.vip_priority,
                )
            )

        if not payload.replace:
            existing = self._collect_all(
                lambda c: self._repo.list_tables(event_id, limit=500, cursor=c)
            )
            for ex in existing:
                if ex.table_id not in seen_ids and ex.label.lower() in seen_labels:
                    raise ConflictError(
                        f"Table label '{ex.label}' already exists on another table"
                    )

        return self._repo.put_tables(event_id, tables, replace=payload.replace)

    def update_table(
        self, event_id: str, table_id: str, payload: TableUpdateRequest
    ) -> VenueTable:
        event = self._require_event(event_id)
        existing = self._repo.get_table(event_id, table_id)
        if existing is None:
            raise NotFoundError(f"Table '{table_id}' not found in event '{event_id}'")

        updates = payload.model_dump(exclude_unset=True)
        if "zone_id" in updates:
            self._validate_table_zone(event, updates["zone_id"])

        if "label" in updates and updates["label"] is not None:
            new_label_lower = updates["label"].lower()
            all_tables = self._collect_all(
                lambda c: self._repo.list_tables(event_id, limit=500, cursor=c)
            )
            for other in all_tables:
                if other.table_id != table_id and other.label.lower() == new_label_lower:
                    raise ConflictError(f"Table label '{updates['label']}' already exists")

        updated = existing.model_copy(update=updates)
        return self._repo.upsert_table(updated)

    def list_tables(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[VenueTable]:
        self._require_event(event_id)
        try:
            return self._repo.list_tables(event_id, limit=limit, cursor=cursor)
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

    # --- Guests ---
    def add_guest(self, event_id: str, payload: GuestCreateRequest) -> Guest:
        self._require_event(event_id)
        guest = Guest(
            guest_id=str(uuid.uuid4()),
            event_id=event_id,
            name=payload.name,
            side=payload.side,
            group_id=payload.group_id,
            rsvp_status=payload.rsvp_status,
            is_elderly=payload.is_elderly,
            needs_wheelchair=payload.needs_wheelchair,
            vip_tier=payload.vip_tier,
            meal_tag=payload.meal_tag,
            notes=payload.notes,
        )
        return self._repo.upsert_guest(guest)

    def update_guest(
        self, event_id: str, guest_id: str, payload: GuestUpdateRequest
    ) -> Guest:
        self._require_event(event_id)
        existing = self._repo.get_guest(event_id, guest_id)
        if existing is None:
            raise NotFoundError(f"Guest '{guest_id}' not found in event '{event_id}'")
        updates = payload.model_dump(exclude_unset=True)
        updated = existing.model_copy(update=updates)
        return self._repo.upsert_guest(updated)

    def delete_guest(self, event_id: str, guest_id: str) -> None:
        self._require_event(event_id)
        deleted = self._repo.delete_guest(event_id, guest_id)
        if not deleted:
            raise NotFoundError(f"Guest '{guest_id}' not found in event '{event_id}'")
        self._repo.delete_conflicts_for_guest(event_id, guest_id)

    def list_guests(
        self,
        event_id: str,
        *,
        limit: int = 100,
        cursor: Optional[str] = None,
        guest_filter: Optional[GuestFilter] = None,
    ) -> PageResult[Guest]:
        self._require_event(event_id)
        try:
            return self._repo.list_guests(
                event_id, limit=limit, cursor=cursor, guest_filter=guest_filter
            )
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

    # --- Guest Conflicts ---
    def add_conflict(self, event_id: str, payload: ConflictCreateRequest) -> GuestConflict:
        self._require_event(event_id)

        if payload.guest_a_id == payload.guest_b_id:
            raise DomainValidationError("A guest cannot have a conflict with themselves")

        guest_a = self._repo.get_guest(event_id, payload.guest_a_id)
        if guest_a is None:
            raise NotFoundError(
                f"Guest '{payload.guest_a_id}' does not belong to event '{event_id}'"
            )

        guest_b = self._repo.get_guest(event_id, payload.guest_b_id)
        if guest_b is None:
            raise NotFoundError(
                f"Guest '{payload.guest_b_id}' does not belong to event '{event_id}'"
            )

        existing = self._repo.find_conflict_by_pair(
            event_id, payload.guest_a_id, payload.guest_b_id
        )
        if existing is not None:
            raise ConflictError(
                f"Conflict between '{guest_a.name}' and '{guest_b.name}' already exists"
            )

        conflict = GuestConflict(
            conflict_id=str(uuid.uuid4()),
            event_id=event_id,
            guest_a_id=payload.guest_a_id,
            guest_b_id=payload.guest_b_id,
            reason=payload.reason,
        )
        return self._repo.upsert_conflict(conflict)

    def delete_conflict(self, event_id: str, conflict_id: str) -> None:
        self._require_event(event_id)
        deleted = self._repo.delete_conflict(event_id, conflict_id)
        if not deleted:
            raise NotFoundError(
                f"Conflict '{conflict_id}' not found in event '{event_id}'"
            )

    def list_conflicts(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[GuestConflict]:
        self._require_event(event_id)
        try:
            return self._repo.list_conflicts(event_id, limit=limit, cursor=cursor)
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

    @staticmethod
    def _collect_all(fetch_page) -> list:
        items = []
        cursor: Optional[str] = None
        while True:
            page = fetch_page(cursor)
            items.extend(page.items)
            if page.next_cursor is None:
                break
            cursor = page.next_cursor
        return items
