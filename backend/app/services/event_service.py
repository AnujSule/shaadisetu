"""Core wedding management services for events, tables, guests, and conflicts."""

from datetime import datetime, timezone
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
    LayoutSnapshotCreateRequest,
    LayoutValidationResponse,
    TableDeleteResponse,
    TablesPutRequest,
    TableUpdateRequest,
    VenueLayoutPutRequest,
    VenueLayoutResponse,
    VenueLayoutValidateRequest,
)
from app.models.domain import (
    AuditLogEntry,
    Event,
    EventMember,
    EventRole,
    Guest,
    GuestConflict,
    GuestFilter,
    PageResult,
    RsvpStatus,
    User,
    VenueLayoutSnapshot,
    VenueTable,
)
from app.services.auth_service import format_actor
from app.services.exceptions import (
    ConcurrencyConflictError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
)
from app.services.layout_geometry import validate_layout
from app.services.realtime import broadcaster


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

    def __init__(self, repo: EventRepository, *, actor: Optional[User] = None) -> None:
        self._repo = repo
        self._actor = actor

    def _require_event(self, event_id: str, *, for_update: bool = False) -> Event:
        event = self._repo.get_event(event_id, for_update=for_update)
        if event is None:
            raise NotFoundError(f"Event '{event_id}' not found")
        return event

    def _audit(
        self,
        *,
        event_id: str,
        entity_type: str,
        entity_id: str,
        action: str,
        summary: str,
        details: Optional[dict[str, object]] = None,
    ) -> None:
        actor_label, actor_id = format_actor(self._actor)
        self._repo.record_audit_log(
            AuditLogEntry(
                event_id=event_id,
                entity_type=entity_type,
                entity_id=entity_id,
                action=action,
                actor=actor_label,
                actor_user_id=actor_id,
                summary=summary,
                details=details or {},
            )
        )

    def _notify(
        self,
        event_id: str,
        change_type: str,
        details: Optional[dict[str, object]] = None,
    ) -> None:
        actor_label, actor_id = format_actor(self._actor)
        broadcaster.publish_sync(
            event_id,
            change_type=change_type,
            actor=actor_label,
            actor_user_id=actor_id,
            details=details,
        )

    # --- Events ---
    def create_event(self, payload: EventCreateRequest) -> Event:
        now = datetime.now(timezone.utc)
        owner_id = self._actor.user_id if self._actor is not None else None
        event = Event(
            event_id=str(uuid.uuid4()),
            name=payload.name,
            date=payload.date,
            venue_name=payload.venue_name,
            owner_user_id=owner_id,
            zones=payload.zones,
            fixtures=payload.fixtures,
            venue_width=payload.venue_width,
            venue_height=payload.venue_height,
            grid_size=payload.grid_size,
            version=1,
            created_at=now,
            updated_at=now,
        )
        with self._repo.transaction():
            created = self._repo.create_event(event)
            if self._actor is not None:
                self._repo.upsert_event_member(
                    EventMember(
                        event_id=created.event_id,
                        user_id=self._actor.user_id,
                        role=EventRole.OWNER,
                        joined_at=now,
                    )
                )
            self._audit(
                event_id=created.event_id,
                entity_type="event",
                entity_id=created.event_id,
                action="event.created",
                summary=f"Created wedding event '{created.name}'",
                details={"date": created.date, "venue_name": created.venue_name},
            )
            return created

    def list_events(self, *, limit: int = 100, cursor: Optional[str] = None) -> PageResult[Event]:
        try:
            return self._repo.list_events(limit=limit, cursor=cursor)
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

    def list_events_for_user(
        self, user_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[tuple[Event, EventRole]]:
        try:
            return self._repo.list_events_for_user(user_id, limit=limit, cursor=cursor)
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

    def update_event(self, event_id: str, payload: EventUpdateRequest) -> Event:
        with self._repo.transaction():
            event = self._require_event(event_id, for_update=True)
            if (
                payload.expected_version is not None
                and event.version != payload.expected_version
            ):
                raise ConcurrencyConflictError(
                    f"Event '{event_id}' was modified concurrently "
                    f"(expected version {payload.expected_version}, current version {event.version})."
                )
            updates = payload.model_dump(exclude_unset=True, exclude={"expected_version"})
            # Keep structured fields as model instances so model_copy stores typed values.
            if "zones" in updates and payload.zones is not None:
                updates["zones"] = payload.zones
            if "fixtures" in updates and payload.fixtures is not None:
                updates["fixtures"] = payload.fixtures

            if "zones" in updates and updates["zones"] is not None:
                new_zone_ids = {z.zone_id for z in payload.zones or []}
                tables = self._collect_all(
                    lambda c: self._repo.list_tables(event_id, limit=500, cursor=c)
                )
                orphaned = [
                    t.label
                    for t in tables
                    if t.zone_id is not None and t.zone_id not in new_zone_ids
                ]
                if orphaned:
                    raise DomainValidationError(
                        f"Cannot remove zones still referenced by tables: {', '.join(orphaned)}"
                    )

            updates["version"] = event.version + 1
            updates["updated_at"] = datetime.now(timezone.utc)
            updated = event.model_copy(update=updates)
            try:
                # model_copy skips validators, so re-run them (duplicate zone/fixture ids).
                updated = Event.model_validate(updated.model_dump())
            except ValueError as exc:
                raise DomainValidationError(str(exc)) from exc
            saved = self._repo.update_event(
                updated, expected_version=payload.expected_version
            )
            self._audit(
                event_id=event_id,
                entity_type="event",
                entity_id=event_id,
                action="event.updated",
                summary=f"Updated event '{saved.name}' (v{saved.version})",
                details={
                    "fields": sorted(k for k in updates.keys() if k not in {"version", "updated_at"}),
                    "version": saved.version,
                },
            )
        self._notify(event_id, "event.updated", {"version": saved.version})
        return saved

    def get_workspace(
        self, event_id: str, *, my_role: Optional[EventRole] = None
    ) -> EventWorkspaceResponse:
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
            my_role=my_role,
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
        with self._repo.transaction():
            event = self._require_event(event_id, for_update=True)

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
                        width=item.width,
                        height=item.height,
                        rotation_deg=item.rotation_deg,
                        purpose=item.purpose,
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

            saved = self._repo.put_tables(event_id, tables, replace=payload.replace)
            bumped = self._repo.update_event(
                event.model_copy(
                    update={
                        "version": event.version + 1,
                        "updated_at": datetime.now(timezone.utc),
                    }
                ),
                expected_version=event.version,
            )
            self._audit(
                event_id=event_id,
                entity_type="table",
                entity_id=event_id,
                action="tables.saved",
                summary=f"Saved {len(saved)} table(s) (replace={payload.replace}, v{bumped.version})",
                details={"count": len(saved), "replace": payload.replace, "version": bumped.version},
            )
        self._notify(event_id, "table.updated", {"version": bumped.version})
        return saved

    def update_table(
        self, event_id: str, table_id: str, payload: TableUpdateRequest
    ) -> VenueTable:
        with self._repo.transaction():
            event = self._require_event(event_id, for_update=True)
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
            try:
                # Re-run validators so a shape change refills a cleared footprint.
                updated = VenueTable.model_validate(updated.model_dump())
            except ValueError as exc:
                raise DomainValidationError(str(exc)) from exc
            saved = self._repo.upsert_table(updated)
            bumped = self._repo.update_event(
                event.model_copy(
                    update={
                        "version": event.version + 1,
                        "updated_at": datetime.now(timezone.utc),
                    }
                ),
                expected_version=event.version,
            )
            self._audit(
                event_id=event_id,
                entity_type="table",
                entity_id=saved.table_id,
                action="table.updated",
                summary=f"Updated table '{saved.label}' (v{bumped.version})",
                details={"fields": sorted(updates.keys()), "version": bumped.version},
            )
        self._notify(event_id, "table.updated", {"version": bumped.version, "table_id": saved.table_id})
        return saved

    def delete_table(self, event_id: str, table_id: str) -> TableDeleteResponse:
        """Remove a table from the floor plan, refusing while guests are seated at it.

        Seat assignments are plan state the optimizer and its metrics depend on, so a
        table that still holds guests in any persisted plan cannot be deleted: the
        organizer must move or unseat those guests on the canvas first.
        """
        with self._repo.transaction():
            event = self._require_event(event_id, for_update=True)
            existing = self._repo.get_table(event_id, table_id)
            if existing is None:
                raise NotFoundError(f"Table '{table_id}' not found in event '{event_id}'")

            plans = self._collect_all(
                lambda c: self._repo.list_plans(event_id, limit=500, cursor=c)
            )
            blocking: list[str] = []
            for plan in plans:
                assignments = self._collect_all(
                    lambda c, pid=plan.plan_id: self._repo.list_plan_assignments(
                        event_id, pid, limit=500, cursor=c
                    )
                )
                seated = sum(1 for a in assignments if a.table_id == table_id)
                if seated:
                    blocking.append(f"v{plan.version} ({seated} guest(s))")
            if blocking:
                raise ConflictError(
                    f"Table '{existing.label}' still holds seated guests in "
                    f"{', '.join(blocking)}. Move or unseat them before deleting the table."
                )

            deleted = self._repo.delete_table(event_id, table_id)
            remaining = self._collect_all(
                lambda c: self._repo.list_tables(event_id, limit=500, cursor=c)
            )
            bumped = self._repo.update_event(
                event.model_copy(
                    update={
                        "version": event.version + 1,
                        "updated_at": datetime.now(timezone.utc),
                    }
                ),
                expected_version=event.version,
            )
            self._audit(
                event_id=event_id,
                entity_type="table",
                entity_id=table_id,
                action="table.deleted",
                summary=f"Deleted table '{existing.label}' (v{bumped.version})",
                details={
                    "label": existing.label,
                    "remaining_tables": len(remaining),
                    "version": bumped.version,
                },
            )
        self._notify(event_id, "table.updated", {"version": bumped.version, "table_id": table_id})
        return TableDeleteResponse(
            table_id=table_id, deleted=deleted, remaining_tables=len(remaining)
        )

    def list_tables(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[VenueTable]:
        self._require_event(event_id)
        try:
            return self._repo.list_tables(event_id, limit=limit, cursor=cursor)
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

    # --- Venue Layout (Phase 4 interactive canvas) ---
    def get_layout(self, event_id: str) -> VenueLayoutResponse:
        """Return the complete top-down floor plan plus any live placement issues."""
        event = self._require_event(event_id)
        tables = self._collect_all(
            lambda c: self._repo.list_tables(event_id, limit=500, cursor=c)
        )
        issues = validate_layout(
            venue_width=event.venue_width,
            venue_height=event.venue_height,
            zones=event.zones,
            fixtures=event.fixtures,
            tables=tables,
        )
        return VenueLayoutResponse(
            event_id=event.event_id,
            venue_name=event.venue_name,
            venue_width=event.venue_width,
            venue_height=event.venue_height,
            grid_size=event.grid_size,
            zones=event.zones,
            fixtures=event.fixtures,
            tables=tables,
            issues=issues,
            event_version=event.version,
        )

    def _merge_layout_tables(
        self, existing: list[VenueTable], geometry: Optional[list]
    ) -> list[VenueTable]:
        """Apply geometry-only overrides onto the stored tables, keeping the rest."""
        if geometry is None:
            return existing
        by_id = {t.table_id: t for t in existing}
        merged: list[VenueTable] = []
        for item in geometry:
            table = by_id.get(item.table_id)
            if table is None:
                raise NotFoundError(
                    f"Layout references unknown table '{item.table_id}'"
                )
            updates = item.model_dump(exclude_unset=True, exclude={"table_id"})
            candidate = table.model_copy(update=updates)
            try:
                merged.append(VenueTable.model_validate(candidate.model_dump()))
            except ValueError as exc:
                raise DomainValidationError(
                    f"Invalid geometry for table '{table.label}': {exc}"
                ) from exc
        touched = {t.table_id for t in merged}
        merged.extend(t for t in existing if t.table_id not in touched)
        return merged

    def validate_layout_request(
        self, event_id: str, payload: VenueLayoutValidateRequest
    ) -> LayoutValidationResponse:
        """Dry-run a prospective floor plan without writing anything."""
        event = self._require_event(event_id)
        existing_tables = self._collect_all(
            lambda c: self._repo.list_tables(event_id, limit=500, cursor=c)
        )
        issues = validate_layout(
            venue_width=payload.venue_width or event.venue_width,
            venue_height=payload.venue_height or event.venue_height,
            zones=payload.zones if payload.zones is not None else event.zones,
            fixtures=(
                payload.fixtures if payload.fixtures is not None else event.fixtures
            ),
            tables=self._merge_layout_tables(existing_tables, payload.tables),
        )
        errors = sum(1 for i in issues if i.severity == "error")
        return LayoutValidationResponse(
            is_valid=errors == 0,
            error_count=errors,
            warning_count=len(issues) - errors,
            issues=issues,
        )

    def put_layout(
        self, event_id: str, payload: VenueLayoutPutRequest
    ) -> VenueLayoutResponse:
        """Atomically persist canvas dimensions, zones, fixtures and table geometry."""
        with self._repo.transaction():
            event = self._require_event(event_id, for_update=True)
            if (
                payload.expected_version is not None
                and event.version != payload.expected_version
            ):
                raise ConcurrencyConflictError(
                    f"Event '{event_id}' layout was modified concurrently "
                    f"(expected version {payload.expected_version}, current version {event.version})."
                )
            existing_tables = self._collect_all(
                lambda c: self._repo.list_tables(event_id, limit=500, cursor=c)
            )

            venue_width = payload.venue_width or event.venue_width
            venue_height = payload.venue_height or event.venue_height
            grid_size = payload.grid_size or event.grid_size
            zones = payload.zones if payload.zones is not None else event.zones
            fixtures = payload.fixtures if payload.fixtures is not None else event.fixtures
            merged_tables = self._merge_layout_tables(existing_tables, payload.tables)

            zone_ids = {z.zone_id for z in zones}
            orphaned = [
                t.label
                for t in merged_tables
                if t.zone_id is not None and t.zone_id not in zone_ids
            ]
            if orphaned:
                raise DomainValidationError(
                    f"Cannot remove zones still referenced by tables: {', '.join(orphaned)}"
                )

            issues = validate_layout(
                venue_width=venue_width,
                venue_height=venue_height,
                zones=zones,
                fixtures=fixtures,
                tables=merged_tables,
            )
            errors = [i for i in issues if i.severity == "error"]
            if errors and payload.enforce_validation:
                raise DomainValidationError(
                    "Layout has invalid table placement: "
                    + "; ".join(i.message for i in errors[:10])
                    + (f" (+{len(errors) - 10} more)" if len(errors) > 10 else "")
                )

            try:
                updated_event = Event.model_validate(
                    event.model_copy(
                        update={
                            "venue_width": venue_width,
                            "venue_height": venue_height,
                            "grid_size": grid_size,
                            "zones": zones,
                            "fixtures": fixtures,
                            "version": event.version + 1,
                            "updated_at": datetime.now(timezone.utc),
                        }
                    ).model_dump()
                )
            except ValueError as exc:
                raise DomainValidationError(str(exc)) from exc

            self._repo.update_event(
                updated_event, expected_version=payload.expected_version
            )
            if payload.tables is not None:
                self._repo.put_tables(event_id, merged_tables, replace=True)

            self._audit(
                event_id=event_id,
                entity_type="layout",
                entity_id=event_id,
                action="layout.saved",
                summary=f"Saved floor plan layout (v{updated_event.version})",
                details={
                    "version": updated_event.version,
                    "zones_count": len(zones),
                    "fixtures_count": len(fixtures),
                    "tables_updated": len(payload.tables) if payload.tables is not None else 0,
                    "warning_count": len(issues) - len(errors),
                },
            )
            result = self.get_layout(event_id)
        self._notify(event_id, "layout.saved", {"version": updated_event.version})
        return result

    # --- Venue Layout Snapshots ---
    def save_layout_snapshot(
        self, event_id: str, payload: LayoutSnapshotCreateRequest
    ) -> VenueLayoutSnapshot:
        """Capture the current floor plan under a restorable name."""
        with self._repo.transaction():
            event = self._require_event(event_id)
            tables = self._collect_all(
                lambda c: self._repo.list_tables(event_id, limit=500, cursor=c)
            )
            snapshot = VenueLayoutSnapshot(
                event_id=event_id,
                name=payload.name,
                description=payload.description,
                venue_width=event.venue_width,
                venue_height=event.venue_height,
                grid_size=event.grid_size,
                zones=event.zones,
                fixtures=event.fixtures,
                tables=tables,
            )
            saved = self._repo.save_layout_snapshot(snapshot)
            self._audit(
                event_id=event_id,
                entity_type="layout_snapshot",
                entity_id=saved.snapshot_id,
                action="layout_snapshot.created",
                summary=f"Saved layout snapshot '{saved.name}'",
                details={"tables_count": len(tables), "fixtures_count": len(event.fixtures)},
            )
            return saved

    def list_layout_snapshots(
        self, event_id: str, *, limit: int = 50, cursor: Optional[str] = None
    ) -> PageResult[VenueLayoutSnapshot]:
        self._require_event(event_id)
        try:
            return self._repo.list_layout_snapshots(event_id, limit=limit, cursor=cursor)
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

    def restore_layout_snapshot(
        self, event_id: str, snapshot_id: str
    ) -> VenueLayoutResponse:
        """Restore a saved floor plan, keeping tables that the snapshot still contains.

        Tables created after the snapshot was taken are left untouched rather than
        deleted, because deleting them would silently discard their seat assignments.
        """
        with self._repo.transaction():
            event = self._require_event(event_id, for_update=True)
            snapshot = self._repo.get_layout_snapshot(event_id, snapshot_id)
            if snapshot is None:
                raise NotFoundError(
                    f"Layout snapshot '{snapshot_id}' not found for event '{event_id}'"
                )

            existing_tables = self._collect_all(
                lambda c: self._repo.list_tables(event_id, limit=500, cursor=c)
            )
            snapshot_geometry = {t.table_id: t for t in snapshot.tables}
            restored: list[VenueTable] = []
            for table in existing_tables:
                saved = snapshot_geometry.get(table.table_id)
                if saved is None:
                    restored.append(table)
                    continue
                restored.append(
                    table.model_copy(
                        update={
                            "x": saved.x,
                            "y": saved.y,
                            "width": saved.width,
                            "height": saved.height,
                            "rotation_deg": saved.rotation_deg,
                            "shape": saved.shape,
                            "purpose": saved.purpose,
                            "zone_id": saved.zone_id,
                        }
                    )
                )

            zone_ids = {z.zone_id for z in snapshot.zones}
            for table in restored:
                if table.zone_id is not None and table.zone_id not in zone_ids:
                    raise DomainValidationError(
                        f"Cannot restore snapshot '{snapshot.name}': table '{table.label}' "
                        f"references zone '{table.zone_id}' which the snapshot does not contain."
                    )

            updated_event = event.model_copy(
                update={
                    "venue_width": snapshot.venue_width,
                    "venue_height": snapshot.venue_height,
                    "grid_size": snapshot.grid_size,
                    "zones": snapshot.zones,
                    "fixtures": snapshot.fixtures,
                    "version": event.version + 1,
                    "updated_at": datetime.now(timezone.utc),
                }
            )
            self._repo.update_event(Event.model_validate(updated_event.model_dump()))
            self._repo.put_tables(event_id, restored, replace=True)
            self._audit(
                event_id=event_id,
                entity_type="layout_snapshot",
                entity_id=snapshot_id,
                action="layout_snapshot.restored",
                summary=f"Restored layout snapshot '{snapshot.name}' (v{updated_event.version})",
                details={"snapshot_name": snapshot.name, "version": updated_event.version},
            )
            result = self.get_layout(event_id)
        self._notify(event_id, "layout.saved", {"version": updated_event.version, "snapshot_id": snapshot_id})
        return result

    def delete_layout_snapshot(self, event_id: str, snapshot_id: str) -> None:
        with self._repo.transaction():
            self._require_event(event_id)
            if not self._repo.delete_layout_snapshot(event_id, snapshot_id):
                raise NotFoundError(
                    f"Layout snapshot '{snapshot_id}' not found for event '{event_id}'"
                )
            self._audit(
                event_id=event_id,
                entity_type="layout_snapshot",
                entity_id=snapshot_id,
                action="layout_snapshot.deleted",
                summary=f"Deleted layout snapshot '{snapshot_id}'",
            )

    # --- Guests ---
    def add_guest(self, event_id: str, payload: GuestCreateRequest) -> Guest:
        with self._repo.transaction():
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
            saved = self._repo.upsert_guest(guest)
            self._audit(
                event_id=event_id,
                entity_type="guest",
                entity_id=saved.guest_id,
                action="guest.created",
                summary=f"Added guest '{saved.name}' ({saved.group_id})",
                details={"rsvp_status": saved.rsvp_status.value, "side": saved.side.value},
            )
        self._notify(event_id, "guest.updated", {"guest_id": saved.guest_id})
        return saved

    def update_guest(
        self, event_id: str, guest_id: str, payload: GuestUpdateRequest
    ) -> Guest:
        with self._repo.transaction():
            self._require_event(event_id)
            existing = self._repo.get_guest(event_id, guest_id)
            if existing is None:
                raise NotFoundError(f"Guest '{guest_id}' not found in event '{event_id}'")
            updates = payload.model_dump(exclude_unset=True)
            updated = existing.model_copy(update=updates)
            saved = self._repo.upsert_guest(updated)
            self._audit(
                event_id=event_id,
                entity_type="guest",
                entity_id=saved.guest_id,
                action="guest.updated",
                summary=f"Updated guest '{saved.name}'",
                details={"fields": sorted(updates.keys())},
            )
        self._notify(event_id, "guest.updated", {"guest_id": saved.guest_id})
        return saved

    def delete_guest(self, event_id: str, guest_id: str) -> None:
        with self._repo.transaction():
            self._require_event(event_id)
            existing = self._repo.get_guest(event_id, guest_id)
            if existing is None:
                raise NotFoundError(f"Guest '{guest_id}' not found in event '{event_id}'")
            self._repo.delete_guest(event_id, guest_id)
            self._repo.delete_conflicts_for_guest(event_id, guest_id)
            self._repo.recount_plan_assignments(event_id)
            self._audit(
                event_id=event_id,
                entity_type="guest",
                entity_id=guest_id,
                action="guest.deleted",
                summary=f"Deleted guest '{existing.name}'",
                details={"name": existing.name, "group_id": existing.group_id},
            )
        self._notify(event_id, "guest.updated", {"guest_id": guest_id, "deleted": True})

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
        with self._repo.transaction():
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
            saved = self._repo.upsert_conflict(conflict)
            self._audit(
                event_id=event_id,
                entity_type="conflict",
                entity_id=saved.conflict_id,
                action="conflict.created",
                summary=f"Added conflict between '{guest_a.name}' and '{guest_b.name}'",
                details={
                    "guest_a_id": saved.guest_a_id,
                    "guest_b_id": saved.guest_b_id,
                    "reason": saved.reason,
                },
            )
        self._notify(event_id, "conflict.updated", {"conflict_id": saved.conflict_id})
        return saved

    def delete_conflict(self, event_id: str, conflict_id: str) -> None:
        with self._repo.transaction():
            self._require_event(event_id)
            deleted = self._repo.delete_conflict(event_id, conflict_id)
            if not deleted:
                raise NotFoundError(
                    f"Conflict '{conflict_id}' not found in event '{event_id}'"
                )
            self._audit(
                event_id=event_id,
                entity_type="conflict",
                entity_id=conflict_id,
                action="conflict.deleted",
                summary=f"Deleted conflict '{conflict_id}'",
            )
        self._notify(event_id, "conflict.updated", {"conflict_id": conflict_id, "deleted": True})

    def list_conflicts(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[GuestConflict]:
        self._require_event(event_id)
        try:
            return self._repo.list_conflicts(event_id, limit=limit, cursor=cursor)
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

    # --- Audit History ---
    def list_audit_logs(
        self,
        event_id: str,
        *,
        limit: int = 100,
        cursor: Optional[str] = None,
        entity_type: Optional[str] = None,
        action: Optional[str] = None,
    ) -> PageResult[AuditLogEntry]:
        self._require_event(event_id)
        try:
            return self._repo.list_audit_logs(
                event_id,
                limit=limit,
                cursor=cursor,
                entity_type=entity_type,
                action=action,
            )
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
