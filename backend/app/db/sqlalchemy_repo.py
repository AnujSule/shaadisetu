"""SQLAlchemy 2.x repository implementation supporting SQLite (WAL) and PostgreSQL."""

import base64
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import threading
from typing import Optional, TypeVar

from sqlalchemy import Engine, delete, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.db.base import EventRepository
from app.db.engine import (
    build_engine,
    get_current_alembic_revision,
    is_sqlite_url,
    run_migrations,
)
from app.db.orm import (
    AuditLogRow,
    EventInvitationRow,
    EventMemberRow,
    EventRow,
    GuestConflictRow,
    GuestRow,
    SeatAssignmentRow,
    SeatingPlanRow,
    UserRow,
    UserSessionRow,
    VenueFixtureRow,
    VenueLayoutSnapshotRow,
    VenueTableRow,
    VenueZoneRow,
)
from app.models.domain import (
    AuditLogEntry,
    DiagnosticItem,
    Event,
    EventInvitation,
    EventMember,
    EventRole,
    EventWorkspace,
    FixtureKind,
    Guest,
    GuestConflict,
    GuestFilter,
    InvitationStatus,
    PageResult,
    PlanStatus,
    PlanTrigger,
    RsvpStatus,
    SeatAssignment,
    SeatingPlan,
    Side,
    TablePurpose,
    TableShape,
    User,
    UserSession,
    VenueFixture,
    VenueLayoutSnapshot,
    VenueTable,
    VenueZone,
)
from app.services.exceptions import (
    ConcurrencyConflictError,
    ConflictError,
    DomainValidationError,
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


def _escape_like(needle: str) -> str:
    return needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class SQLAlchemyRepository(EventRepository):
    """ACID relational repository backed by SQLite (local WAL) or PostgreSQL (prod)."""

    def __init__(self, engine: Engine, *, is_sqlite: bool) -> None:
        self._engine = engine
        self._is_sqlite = is_sqlite
        self._local = threading.local()

    @classmethod
    def from_url(
        cls,
        database_url: str,
        *,
        auto_migrate: bool = True,
        sqlite_busy_timeout_ms: int = 5000,
        pool_size: int = 5,
        max_overflow: int = 10,
    ) -> "SQLAlchemyRepository":
        if auto_migrate:
            run_migrations(database_url)
        engine = build_engine(
            database_url,
            sqlite_busy_timeout_ms=sqlite_busy_timeout_ms,
            pool_size=pool_size,
            max_overflow=max_overflow,
        )
        return cls(engine, is_sqlite=is_sqlite_url(database_url))

    @property
    def engine(self) -> Engine:
        return self._engine

    def dispose(self) -> None:
        session: Optional[Session] = getattr(self._local, "session", None)
        if session is not None:
            try:
                session.close()
            finally:
                self._local.session = None
                self._local.depth = 0
        self._engine.dispose()

    def ping(self) -> bool:
        try:
            with self._engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    def alembic_revision(self) -> Optional[str]:
        return get_current_alembic_revision(self._engine)

    # --- Transaction management (thread-local, re-entrant via SAVEPOINT) ---
    @contextmanager
    def transaction(self) -> Iterator[None]:
        depth: int = getattr(self._local, "depth", 0)
        if depth > 0:
            session: Session = self._local.session
            self._local.depth = depth + 1
            try:
                with session.begin_nested():
                    yield
            except OperationalError as exc:
                self._maybe_raise_busy(exc)
                raise
            finally:
                self._local.depth = depth
            return

        conn = self._engine.connect()
        conn.info["write_tx"] = True
        session = Session(bind=conn, expire_on_commit=False, future=True)
        self._local.session = session
        self._local.depth = 1
        try:
            session.begin()
            yield
            session.commit()
        except OperationalError as exc:
            session.rollback()
            self._maybe_raise_busy(exc)
            raise
        except Exception:
            session.rollback()
            raise
        finally:
            self._local.depth = 0
            self._local.session = None
            session.close()
            conn.info.pop("write_tx", None)
            conn.close()

    @contextmanager
    def _read_session(self) -> Iterator[Session]:
        active: Optional[Session] = getattr(self._local, "session", None)
        if active is not None:
            yield active
            return
        with Session(self._engine, expire_on_commit=False, future=True) as session:
            yield session

    def _active_session(self) -> Session:
        active: Optional[Session] = getattr(self._local, "session", None)
        if active is None:
            raise RuntimeError("Write operation called outside of repository transaction")
        return active

    @staticmethod
    def _maybe_raise_busy(exc: OperationalError) -> None:
        msg = str(exc).lower()
        if "locked" in msg or "busy" in msg or "deadlock" in msg:
            raise ConcurrencyConflictError(
                "Database is busy due to a concurrent write. Please retry the request."
            ) from exc

    def _apply_for_update(self, stmt, *, for_update: bool):
        if for_update and not self._is_sqlite:
            return stmt.with_for_update()
        return stmt

    # --- Hydration helpers ---
    @staticmethod
    def _row_to_zone(row: VenueZoneRow) -> VenueZone:
        return VenueZone(
            zone_id=row.zone_id,
            name=row.name,
            is_warm=row.is_warm,
            near_draught=row.near_draught,
            near_stage=row.near_stage,
            is_accessible_route=row.is_accessible_route,
            x=row.x,
            y=row.y,
            width=row.width,
            height=row.height,
        )

    @staticmethod
    def _row_to_fixture(row: VenueFixtureRow) -> VenueFixture:
        return VenueFixture(
            fixture_id=row.fixture_id,
            kind=FixtureKind(row.kind),
            label=row.label,
            x=row.x,
            y=row.y,
            width=row.width,
            height=row.height,
            rotation_deg=row.rotation_deg,
            is_blocking=row.is_blocking,
            notes=row.notes,
        )

    def _hydrate_event(self, session: Session, row: EventRow) -> Event:
        zones = [
            self._row_to_zone(z)
            for z in session.scalars(
                select(VenueZoneRow)
                .where(VenueZoneRow.event_id == row.event_id)
                .order_by(VenueZoneRow.position.asc(), VenueZoneRow.zone_id.asc())
            ).all()
        ]
        fixtures = [
            self._row_to_fixture(f)
            for f in session.scalars(
                select(VenueFixtureRow)
                .where(VenueFixtureRow.event_id == row.event_id)
                .order_by(VenueFixtureRow.position.asc(), VenueFixtureRow.fixture_id.asc())
            ).all()
        ]
        return Event(
            event_id=row.event_id,
            name=row.name,
            date=row.date,
            venue_name=row.venue_name,
            status=row.status,
            owner_user_id=row.owner_user_id,
            active_plan_id=row.active_plan_id,
            zones=zones,
            fixtures=fixtures,
            venue_width=row.venue_width,
            venue_height=row.venue_height,
            grid_size=row.grid_size,
            version=row.version,
            created_at=_ensure_utc(row.created_at),
            updated_at=_ensure_utc(row.updated_at),
        )

    @staticmethod
    def _row_to_table(row: VenueTableRow) -> VenueTable:
        return VenueTable(
            table_id=row.table_id,
            event_id=row.event_id,
            label=row.label,
            capacity=row.capacity,
            shape=TableShape(row.shape),
            x=row.x,
            y=row.y,
            width=row.width,
            height=row.height,
            rotation_deg=row.rotation_deg,
            purpose=TablePurpose(row.purpose),
            zone_id=row.zone_id,
            is_wheelchair_accessible=row.is_wheelchair_accessible,
            is_warm_comfort=row.is_warm_comfort,
            away_from_draughts=row.away_from_draughts,
            vip_priority=row.vip_priority,
        )

    @staticmethod
    def _row_to_guest(row: GuestRow) -> Guest:
        return Guest(
            guest_id=row.guest_id,
            event_id=row.event_id,
            name=row.name,
            side=Side(row.side),
            group_id=row.group_id,
            rsvp_status=RsvpStatus(row.rsvp_status),
            is_elderly=row.is_elderly,
            needs_wheelchair=row.needs_wheelchair,
            vip_tier=row.vip_tier,
            meal_tag=row.meal_tag,
            notes=row.notes,
        )

    @staticmethod
    def _row_to_conflict(row: GuestConflictRow) -> GuestConflict:
        return GuestConflict(
            conflict_id=row.conflict_id,
            event_id=row.event_id,
            guest_a_id=row.guest_a_id,
            guest_b_id=row.guest_b_id,
            reason=row.reason,
        )

    @staticmethod
    def _row_to_plan(row: SeatingPlanRow) -> SeatingPlan:
        return SeatingPlan(
            plan_id=row.plan_id,
            event_id=row.event_id,
            version=row.version,
            revision=row.revision,
            baseline_plan_id=row.baseline_plan_id,
            baseline_revision=row.baseline_revision,
            trigger=PlanTrigger(row.trigger),
            status=PlanStatus(row.status),
            objective_score=row.objective_score,
            satisfaction_pct=row.satisfaction_pct,
            churn_count=row.churn_count,
            assignment_count=row.assignment_count,
            metrics=dict(row.metrics_json or {}),
            diagnostics=[DiagnosticItem.model_validate(d) for d in (row.diagnostics_json or [])],
            created_at=_ensure_utc(row.created_at),
            updated_at=_ensure_utc(row.updated_at),
        )

    @staticmethod
    def _row_to_assignment(row: SeatAssignmentRow) -> SeatAssignment:
        return SeatAssignment(
            plan_id=row.plan_id,
            event_id=row.event_id,
            guest_id=row.guest_id,
            table_id=row.table_id,
            seat_index=row.seat_index,
            is_locked=row.is_locked,
            is_manual=row.is_manual,
            changed_from_table_id=row.changed_from_table_id,
            reasons=list(row.reasons_json or []),
            soft_penalties=list(row.soft_penalties_json or []),
        )

    @staticmethod
    def _row_to_snapshot(row: VenueLayoutSnapshotRow) -> VenueLayoutSnapshot:
        return VenueLayoutSnapshot(
            snapshot_id=row.snapshot_id,
            event_id=row.event_id,
            name=row.name,
            description=row.description,
            venue_width=row.venue_width,
            venue_height=row.venue_height,
            grid_size=row.grid_size,
            zones=[VenueZone.model_validate(z) for z in (row.zones_json or [])],
            fixtures=[VenueFixture.model_validate(f) for f in (row.fixtures_json or [])],
            tables=[VenueTable.model_validate(t) for t in (row.tables_json or [])],
            created_at=_ensure_utc(row.created_at),
        )

    @staticmethod
    def _row_to_audit(row: AuditLogRow) -> AuditLogEntry:
        return AuditLogEntry(
            audit_id=row.audit_id,
            event_id=row.event_id,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            action=row.action,
            actor=row.actor,
            actor_user_id=row.actor_user_id,
            summary=row.summary,
            details=dict(row.details_json or {}),
            created_at=_ensure_utc(row.created_at),
        )

    # --- Internal helpers ---
    def _require_event_row(
        self, session: Session, event_id: str, *, for_update: bool = False
    ) -> EventRow:
        stmt = self._apply_for_update(
            select(EventRow).where(EventRow.event_id == event_id),
            for_update=for_update,
        )
        row = session.scalar(stmt)
        if row is None:
            raise KeyError(f"Event '{event_id}' not found")
        return row

    @staticmethod
    def _sync_zones_and_fixtures(
        session: Session,
        event_id: str,
        zones: list[VenueZone],
        fixtures: list[VenueFixture],
    ) -> None:
        # Upsert zones first so tables referencing new zone_ids pass FK checks;
        # delete removed zones only after checking references via ON DELETE RESTRICT.
        existing_zones = {
            z.zone_id: z
            for z in session.scalars(
                select(VenueZoneRow).where(VenueZoneRow.event_id == event_id)
            ).all()
        }
        incoming_zone_ids = {z.zone_id for z in zones}
        for idx, zone in enumerate(zones):
            row = existing_zones.get(zone.zone_id)
            if row is None:
                session.add(
                    VenueZoneRow(
                        event_id=event_id,
                        zone_id=zone.zone_id,
                        position=idx,
                        name=zone.name,
                        is_warm=zone.is_warm,
                        near_draught=zone.near_draught,
                        near_stage=zone.near_stage,
                        is_accessible_route=zone.is_accessible_route,
                        x=zone.x,
                        y=zone.y,
                        width=zone.width,
                        height=zone.height,
                    )
                )
            else:
                row.position = idx
                row.name = zone.name
                row.is_warm = zone.is_warm
                row.near_draught = zone.near_draught
                row.near_stage = zone.near_stage
                row.is_accessible_route = zone.is_accessible_route
                row.x = zone.x
                row.y = zone.y
                row.width = zone.width
                row.height = zone.height
        session.flush()

        removed_zone_ids = set(existing_zones.keys()) - incoming_zone_ids
        if removed_zone_ids:
            try:
                session.execute(
                    delete(VenueZoneRow).where(
                        VenueZoneRow.event_id == event_id,
                        VenueZoneRow.zone_id.in_(removed_zone_ids),
                    )
                )
                session.flush()
            except IntegrityError as exc:
                raise DomainValidationError(
                    f"Cannot remove zones still referenced by tables: {sorted(removed_zone_ids)}"
                ) from exc

        existing_fixtures = {
            f.fixture_id: f
            for f in session.scalars(
                select(VenueFixtureRow).where(VenueFixtureRow.event_id == event_id)
            ).all()
        }
        incoming_fixture_ids = {f.fixture_id for f in fixtures}
        removed_fixture_ids = set(existing_fixtures.keys()) - incoming_fixture_ids
        if removed_fixture_ids:
            session.execute(
                delete(VenueFixtureRow).where(
                    VenueFixtureRow.event_id == event_id,
                    VenueFixtureRow.fixture_id.in_(removed_fixture_ids),
                )
            )
        for idx, fixture in enumerate(fixtures):
            row = existing_fixtures.get(fixture.fixture_id)
            if row is None:
                session.add(
                    VenueFixtureRow(
                        event_id=event_id,
                        fixture_id=fixture.fixture_id,
                        position=idx,
                        kind=fixture.kind.value,
                        label=fixture.label,
                        x=fixture.x,
                        y=fixture.y,
                        width=fixture.width,
                        height=fixture.height,
                        rotation_deg=fixture.rotation_deg,
                        is_blocking=fixture.is_blocking,
                        notes=fixture.notes,
                    )
                )
            else:
                row.position = idx
                row.kind = fixture.kind.value
                row.label = fixture.label
                row.x = fixture.x
                row.y = fixture.y
                row.width = fixture.width
                row.height = fixture.height
                row.rotation_deg = fixture.rotation_deg
                row.is_blocking = fixture.is_blocking
                row.notes = fixture.notes
        session.flush()

    @staticmethod
    def _assign_table_row_fields(row: VenueTableRow, table: VenueTable) -> None:
        row.label = table.label
        row.label_lower = table.label.lower()
        row.capacity = table.capacity
        row.shape = table.shape.value
        row.x = table.x
        row.y = table.y
        row.width = float(table.width if table.width is not None else 100.0)
        row.height = float(table.height if table.height is not None else 100.0)
        row.rotation_deg = table.rotation_deg
        row.purpose = table.purpose.value
        row.zone_id = table.zone_id
        row.is_wheelchair_accessible = table.is_wheelchair_accessible
        row.is_warm_comfort = table.is_warm_comfort
        row.away_from_draughts = table.away_from_draughts
        row.vip_priority = table.vip_priority

    @staticmethod
    def _assign_guest_row_fields(row: GuestRow, guest: Guest) -> None:
        row.name = guest.name
        row.name_lower = guest.name.lower()
        row.side = guest.side.value
        row.group_id = guest.group_id
        row.rsvp_status = guest.rsvp_status.value
        row.is_elderly = guest.is_elderly
        row.needs_wheelchair = guest.needs_wheelchair
        row.vip_tier = guest.vip_tier
        row.meal_tag = guest.meal_tag
        row.notes = guest.notes

    @staticmethod
    def _paginate_query(
        session: Session, stmt, *, limit: int, cursor: Optional[str], hydrate
    ) -> PageResult:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        offset = _decode_cursor(cursor)
        rows = session.scalars(stmt.offset(offset).limit(limit + 1)).all()
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = _encode_cursor(offset + limit) if has_more else None
        return PageResult(
            items=[hydrate(r) for r in page_rows],
            next_cursor=next_cursor,
            limit=limit,
        )

    # --- Events ---
    def create_event(self, event: Event) -> Event:
        with self.transaction():
            session = self._active_session()
            existing = session.get(EventRow, event.event_id)
            if existing is not None:
                raise ValueError(f"Event '{event.event_id}' already exists")
            created_at = _ensure_utc(event.created_at)
            updated_at = _ensure_utc(event.updated_at)
            row = EventRow(
                event_id=event.event_id,
                name=event.name,
                date=event.date,
                venue_name=event.venue_name,
                status=event.status,
                owner_user_id=event.owner_user_id,
                active_plan_id=event.active_plan_id,
                venue_width=event.venue_width,
                venue_height=event.venue_height,
                grid_size=event.grid_size,
                version=event.version,
                created_at=created_at,
                updated_at=updated_at,
            )
            session.add(row)
            session.flush()
            self._sync_zones_and_fixtures(session, event.event_id, event.zones, event.fixtures)
            return self._hydrate_event(session, row)

    def get_event(self, event_id: str, *, for_update: bool = False) -> Optional[Event]:
        with self._read_session() as session:
            stmt = self._apply_for_update(
                select(EventRow).where(EventRow.event_id == event_id),
                for_update=for_update,
            )
            row = session.scalar(stmt)
            if row is None:
                return None
            return self._hydrate_event(session, row)

    def update_event(
        self, event: Event, *, expected_version: Optional[int] = None
    ) -> Event:
        with self.transaction():
            session = self._active_session()
            row = self._require_event_row(session, event.event_id, for_update=True)
            if expected_version is not None and row.version != expected_version:
                raise ConcurrencyConflictError(
                    f"Event '{event.event_id}' was modified concurrently "
                    f"(expected version {expected_version}, current version {row.version})."
                )
            row.name = event.name
            row.date = event.date
            row.venue_name = event.venue_name
            row.status = event.status
            row.owner_user_id = event.owner_user_id
            row.active_plan_id = event.active_plan_id
            row.venue_width = event.venue_width
            row.venue_height = event.venue_height
            row.grid_size = event.grid_size
            row.version = event.version
            row.updated_at = _ensure_utc(event.updated_at)
            session.flush()
            self._sync_zones_and_fixtures(session, event.event_id, event.zones, event.fixtures)
            return self._hydrate_event(session, row)

    def list_events(
        self, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[Event]:
        with self._read_session() as session:
            stmt = select(EventRow).order_by(EventRow.created_at.asc(), EventRow.event_id.asc())
            return self._paginate_query(
                session,
                stmt,
                limit=limit,
                cursor=cursor,
                hydrate=lambda r: self._hydrate_event(session, r),
            )

    # --- Tables ---
    def put_tables(
        self, event_id: str, tables: list[VenueTable], *, replace: bool = False
    ) -> list[VenueTable]:
        with self.transaction():
            session = self._active_session()
            self._require_event_row(session, event_id)
            for table in tables:
                if table.event_id != event_id:
                    raise ValueError(
                        f"Table '{table.table_id}' event_id '{table.event_id}' != '{event_id}'"
                    )

            existing = {
                t.table_id: t
                for t in session.scalars(
                    select(VenueTableRow).where(VenueTableRow.event_id == event_id)
                ).all()
            }
            incoming_ids = {t.table_id for t in tables}

            if replace:
                removed_ids = set(existing.keys()) - incoming_ids
                if removed_ids:
                    try:
                        session.execute(
                            delete(VenueTableRow).where(
                                VenueTableRow.event_id == event_id,
                                VenueTableRow.table_id.in_(removed_ids),
                            )
                        )
                        session.flush()
                    except IntegrityError as exc:
                        raise ConflictError(
                            "Cannot remove tables that still hold seated guests in a seating plan."
                        ) from exc

            # Temporarily move colliding label_lower values out of the way so label swaps succeed.
            for table in tables:
                row = existing.get(table.table_id)
                if row is not None and row.label_lower != table.label.lower():
                    row.label_lower = f"__swap__{table.table_id}"
            session.flush()

            try:
                for table in tables:
                    row = existing.get(table.table_id)
                    if row is None:
                        new_row = VenueTableRow(
                            table_id=table.table_id,
                            event_id=event_id,
                            label=table.label,
                            label_lower=table.label.lower(),
                            capacity=table.capacity,
                            width=float(table.width if table.width is not None else 100.0),
                            height=float(table.height if table.height is not None else 100.0),
                        )
                        self._assign_table_row_fields(new_row, table)
                        session.add(new_row)
                    else:
                        self._assign_table_row_fields(row, table)
                session.flush()
            except IntegrityError as exc:
                msg = str(exc).lower()
                if "label_lower" in msg:
                    raise ConflictError("Duplicate table label in event.") from exc
                raise DomainValidationError(f"Invalid table persistence state: {exc}") from exc

            return [t.model_copy(deep=True) for t in tables]

    def upsert_table(self, table: VenueTable) -> VenueTable:
        with self.transaction():
            session = self._active_session()
            self._require_event_row(session, table.event_id)
            row = session.scalar(
                select(VenueTableRow).where(
                    VenueTableRow.event_id == table.event_id,
                    VenueTableRow.table_id == table.table_id,
                )
            )
            try:
                if row is None:
                    row = VenueTableRow(
                        table_id=table.table_id,
                        event_id=table.event_id,
                        label=table.label,
                        label_lower=table.label.lower(),
                        capacity=table.capacity,
                        width=float(table.width if table.width is not None else 100.0),
                        height=float(table.height if table.height is not None else 100.0),
                    )
                    self._assign_table_row_fields(row, table)
                    session.add(row)
                else:
                    self._assign_table_row_fields(row, table)
                session.flush()
            except IntegrityError as exc:
                msg = str(exc).lower()
                if "label_lower" in msg:
                    raise ConflictError(f"Table label '{table.label}' already exists") from exc
                raise DomainValidationError(f"Invalid table update: {exc}") from exc
            return self._row_to_table(row)

    def get_table(self, event_id: str, table_id: str) -> Optional[VenueTable]:
        with self._read_session() as session:
            row = session.scalar(
                select(VenueTableRow).where(
                    VenueTableRow.event_id == event_id,
                    VenueTableRow.table_id == table_id,
                )
            )
            return self._row_to_table(row) if row else None

    def delete_table(self, event_id: str, table_id: str) -> bool:
        with self.transaction():
            session = self._active_session()
            try:
                result = session.execute(
                    delete(VenueTableRow).where(
                        VenueTableRow.event_id == event_id,
                        VenueTableRow.table_id == table_id,
                    )
                )
                session.flush()
            except IntegrityError as exc:
                raise ConflictError(
                    "Cannot delete table while seat assignments reference it."
                ) from exc
            return bool(result.rowcount)

    def list_tables(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[VenueTable]:
        with self._read_session() as session:
            stmt = (
                select(VenueTableRow)
                .where(VenueTableRow.event_id == event_id)
                .order_by(VenueTableRow.label.asc(), VenueTableRow.table_id.asc())
            )
            return self._paginate_query(
                session, stmt, limit=limit, cursor=cursor, hydrate=self._row_to_table
            )

    # --- Guests ---
    def upsert_guest(self, guest: Guest) -> Guest:
        with self.transaction():
            session = self._active_session()
            self._require_event_row(session, guest.event_id)
            row = session.scalar(
                select(GuestRow).where(
                    GuestRow.event_id == guest.event_id,
                    GuestRow.guest_id == guest.guest_id,
                )
            )
            if row is None:
                row = GuestRow(
                    guest_id=guest.guest_id,
                    event_id=guest.event_id,
                    name=guest.name,
                    name_lower=guest.name.lower(),
                    group_id=guest.group_id,
                )
                self._assign_guest_row_fields(row, guest)
                session.add(row)
            else:
                self._assign_guest_row_fields(row, guest)
            session.flush()
            return self._row_to_guest(row)

    def replace_guests(self, event_id: str, guests: list[Guest]) -> list[Guest]:
        with self.transaction():
            session = self._active_session()
            self._require_event_row(session, event_id)
            for guest in guests:
                if guest.event_id != event_id:
                    raise ValueError(
                        f"Guest '{guest.guest_id}' event_id '{guest.event_id}' != '{event_id}'"
                    )
            existing = {
                g.guest_id: g
                for g in session.scalars(
                    select(GuestRow).where(GuestRow.event_id == event_id)
                ).all()
            }
            incoming_ids = {g.guest_id for g in guests}
            removed_ids = set(existing.keys()) - incoming_ids
            if removed_ids:
                session.execute(
                    delete(GuestRow).where(
                        GuestRow.event_id == event_id,
                        GuestRow.guest_id.in_(removed_ids),
                    )
                )
            for guest in guests:
                row = existing.get(guest.guest_id)
                if row is None:
                    new_row = GuestRow(
                        guest_id=guest.guest_id,
                        event_id=event_id,
                        name=guest.name,
                        name_lower=guest.name.lower(),
                        group_id=guest.group_id,
                    )
                    self._assign_guest_row_fields(new_row, guest)
                    session.add(new_row)
                else:
                    self._assign_guest_row_fields(row, guest)
            session.flush()
            return [g.model_copy(deep=True) for g in guests]

    def get_guest(self, event_id: str, guest_id: str) -> Optional[Guest]:
        with self._read_session() as session:
            row = session.scalar(
                select(GuestRow).where(
                    GuestRow.event_id == event_id,
                    GuestRow.guest_id == guest_id,
                )
            )
            return self._row_to_guest(row) if row else None

    def delete_guest(self, event_id: str, guest_id: str) -> bool:
        with self.transaction():
            session = self._active_session()
            result = session.execute(
                delete(GuestRow).where(
                    GuestRow.event_id == event_id,
                    GuestRow.guest_id == guest_id,
                )
            )
            session.flush()
            if result.rowcount:
                self.recount_plan_assignments(event_id)
            return bool(result.rowcount)

    def list_guests(
        self,
        event_id: str,
        *,
        limit: int = 100,
        cursor: Optional[str] = None,
        guest_filter: Optional[GuestFilter] = None,
    ) -> PageResult[Guest]:
        with self._read_session() as session:
            stmt = select(GuestRow).where(GuestRow.event_id == event_id)
            if guest_filter is not None:
                if guest_filter.search:
                    pattern = f"%{_escape_like(guest_filter.search.lower())}%"
                    stmt = stmt.where(
                        or_(
                            func.lower(GuestRow.name).like(pattern, escape="\\"),
                            func.lower(GuestRow.group_id).like(pattern, escape="\\"),
                            func.lower(func.coalesce(GuestRow.meal_tag, "")).like(
                                pattern, escape="\\"
                            ),
                            func.lower(func.coalesce(GuestRow.notes, "")).like(
                                pattern, escape="\\"
                            ),
                        )
                    )
                if guest_filter.group_id:
                    stmt = stmt.where(
                        func.lower(GuestRow.group_id) == guest_filter.group_id.lower()
                    )
                if guest_filter.rsvp_status is not None:
                    stmt = stmt.where(GuestRow.rsvp_status == guest_filter.rsvp_status.value)
                if guest_filter.side is not None:
                    stmt = stmt.where(GuestRow.side == guest_filter.side.value)
                if guest_filter.is_elderly is not None:
                    stmt = stmt.where(GuestRow.is_elderly == guest_filter.is_elderly)
                if guest_filter.needs_wheelchair is not None:
                    stmt = stmt.where(
                        GuestRow.needs_wheelchair == guest_filter.needs_wheelchair
                    )
                if guest_filter.meal_tag:
                    stmt = stmt.where(
                        func.lower(func.coalesce(GuestRow.meal_tag, ""))
                        == guest_filter.meal_tag.lower()
                    )
            stmt = stmt.order_by(GuestRow.name_lower.asc(), GuestRow.guest_id.asc())
            return self._paginate_query(
                session, stmt, limit=limit, cursor=cursor, hydrate=self._row_to_guest
            )

    # --- Conflicts ---
    def upsert_conflict(self, conflict: GuestConflict) -> GuestConflict:
        with self.transaction():
            session = self._active_session()
            self._require_event_row(session, conflict.event_id)
            row = session.scalar(
                select(GuestConflictRow).where(
                    GuestConflictRow.event_id == conflict.event_id,
                    GuestConflictRow.conflict_id == conflict.conflict_id,
                )
            )
            try:
                if row is None:
                    row = GuestConflictRow(
                        conflict_id=conflict.conflict_id,
                        event_id=conflict.event_id,
                        guest_a_id=conflict.guest_a_id,
                        guest_b_id=conflict.guest_b_id,
                        reason=conflict.reason,
                    )
                    session.add(row)
                else:
                    row.guest_a_id = conflict.guest_a_id
                    row.guest_b_id = conflict.guest_b_id
                    row.reason = conflict.reason
                session.flush()
            except IntegrityError as exc:
                msg = str(exc).lower()
                if "event_pair" in msg or "guest_conflicts.guest_a_id" in msg or "unique" in msg:
                    raise ConflictError("Conflict between this guest pair already exists.") from exc
                raise DomainValidationError(f"Invalid conflict reference: {exc}") from exc
            return self._row_to_conflict(row)

    def replace_conflicts(
        self, event_id: str, conflicts: list[GuestConflict]
    ) -> list[GuestConflict]:
        with self.transaction():
            session = self._active_session()
            self._require_event_row(session, event_id)
            for conflict in conflicts:
                if conflict.event_id != event_id:
                    raise ValueError(
                        f"Conflict '{conflict.conflict_id}' event_id '{conflict.event_id}' != '{event_id}'"
                    )
            session.execute(
                delete(GuestConflictRow).where(GuestConflictRow.event_id == event_id)
            )
            session.flush()
            for conflict in conflicts:
                session.add(
                    GuestConflictRow(
                        conflict_id=conflict.conflict_id,
                        event_id=event_id,
                        guest_a_id=conflict.guest_a_id,
                        guest_b_id=conflict.guest_b_id,
                        reason=conflict.reason,
                    )
                )
            session.flush()
            return [c.model_copy(deep=True) for c in conflicts]

    def get_conflict(self, event_id: str, conflict_id: str) -> Optional[GuestConflict]:
        with self._read_session() as session:
            row = session.scalar(
                select(GuestConflictRow).where(
                    GuestConflictRow.event_id == event_id,
                    GuestConflictRow.conflict_id == conflict_id,
                )
            )
            return self._row_to_conflict(row) if row else None

    def find_conflict_by_pair(
        self, event_id: str, guest_a_id: str, guest_b_id: str
    ) -> Optional[GuestConflict]:
        low, high = (guest_a_id, guest_b_id) if guest_a_id <= guest_b_id else (guest_b_id, guest_a_id)
        with self._read_session() as session:
            row = session.scalar(
                select(GuestConflictRow).where(
                    GuestConflictRow.event_id == event_id,
                    GuestConflictRow.guest_a_id == low,
                    GuestConflictRow.guest_b_id == high,
                )
            )
            return self._row_to_conflict(row) if row else None

    def delete_conflict(self, event_id: str, conflict_id: str) -> bool:
        with self.transaction():
            session = self._active_session()
            result = session.execute(
                delete(GuestConflictRow).where(
                    GuestConflictRow.event_id == event_id,
                    GuestConflictRow.conflict_id == conflict_id,
                )
            )
            return bool(result.rowcount)

    def delete_conflicts_for_guest(self, event_id: str, guest_id: str) -> int:
        with self.transaction():
            session = self._active_session()
            result = session.execute(
                delete(GuestConflictRow).where(
                    GuestConflictRow.event_id == event_id,
                    or_(
                        GuestConflictRow.guest_a_id == guest_id,
                        GuestConflictRow.guest_b_id == guest_id,
                    ),
                )
            )
            return int(result.rowcount or 0)

    def list_conflicts(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[GuestConflict]:
        with self._read_session() as session:
            stmt = (
                select(GuestConflictRow)
                .where(GuestConflictRow.event_id == event_id)
                .order_by(
                    GuestConflictRow.guest_a_id.asc(),
                    GuestConflictRow.guest_b_id.asc(),
                    GuestConflictRow.conflict_id.asc(),
                )
            )
            return self._paginate_query(
                session, stmt, limit=limit, cursor=cursor, hydrate=self._row_to_conflict
            )

    # --- Plans & Individual Seat Assignments ---
    def save_plan_and_assignments(
        self,
        plan: SeatingPlan,
        assignments: list[SeatAssignment],
        *,
        expected_revision: Optional[int] = None,
    ) -> SeatingPlan:
        with self.transaction():
            session = self._active_session()
            self._require_event_row(session, plan.event_id)

            for assignment in assignments:
                if assignment.event_id != plan.event_id or assignment.plan_id != plan.plan_id:
                    raise ValueError(
                        f"Assignment for guest '{assignment.guest_id}' does not match "
                        f"event '{plan.event_id}' / plan '{plan.plan_id}'"
                    )

            stmt = self._apply_for_update(
                select(SeatingPlanRow).where(SeatingPlanRow.plan_id == plan.plan_id),
                for_update=True,
            )
            row = session.scalar(stmt)
            try:
                if row is None:
                    row = SeatingPlanRow(
                        plan_id=plan.plan_id,
                        event_id=plan.event_id,
                        version=plan.version,
                        revision=plan.revision,
                        baseline_plan_id=plan.baseline_plan_id,
                        baseline_revision=plan.baseline_revision,
                        trigger=plan.trigger.value,
                        status=plan.status.value,
                        objective_score=plan.objective_score,
                        satisfaction_pct=plan.satisfaction_pct,
                        churn_count=plan.churn_count,
                        assignment_count=len(assignments),
                        metrics_json=dict(plan.metrics),
                        diagnostics_json=[d.model_dump() for d in plan.diagnostics],
                        created_at=_ensure_utc(plan.created_at),
                        updated_at=_ensure_utc(plan.updated_at),
                    )
                    session.add(row)
                else:
                    if row.event_id != plan.event_id:
                        raise ValueError(
                            f"Plan '{plan.plan_id}' belongs to event '{row.event_id}', not '{plan.event_id}'"
                        )
                    if expected_revision is not None and row.revision != expected_revision:
                        raise ConcurrencyConflictError(
                            f"Plan '{plan.plan_id}' was modified concurrently "
                            f"(expected revision {expected_revision}, current revision {row.revision})."
                        )
                    row.version = plan.version
                    row.revision = plan.revision
                    row.baseline_plan_id = plan.baseline_plan_id
                    row.baseline_revision = plan.baseline_revision
                    row.trigger = plan.trigger.value
                    row.status = plan.status.value
                    row.objective_score = plan.objective_score
                    row.satisfaction_pct = plan.satisfaction_pct
                    row.churn_count = plan.churn_count
                    row.assignment_count = len(assignments)
                    row.metrics_json = dict(plan.metrics)
                    row.diagnostics_json = [d.model_dump() for d in plan.diagnostics]
                    row.updated_at = _ensure_utc(plan.updated_at)
                session.flush()

                # Replace all assignments for this plan atomically so chair swaps
                # cannot hit transient UNIQUE(plan_id, table_id, seat_index) conflicts.
                session.execute(
                    delete(SeatAssignmentRow).where(
                        SeatAssignmentRow.event_id == plan.event_id,
                        SeatAssignmentRow.plan_id == plan.plan_id,
                    )
                )
                session.flush()
                if assignments:
                    session.add_all(
                        [
                            SeatAssignmentRow(
                                plan_id=a.plan_id,
                                guest_id=a.guest_id,
                                event_id=a.event_id,
                                table_id=a.table_id,
                                seat_index=a.seat_index,
                                is_locked=a.is_locked,
                                is_manual=a.is_manual,
                                changed_from_table_id=a.changed_from_table_id,
                                reasons_json=list(a.reasons),
                                soft_penalties_json=list(a.soft_penalties),
                            )
                            for a in assignments
                        ]
                    )
                    session.flush()
            except IntegrityError as exc:
                msg = str(exc).lower()
                if "event_version" in msg or (
                    "seating_plans.event_id" in msg and "seating_plans.version" in msg
                ):
                    raise ConcurrencyConflictError(
                        f"Plan version {plan.version} already exists for event '{plan.event_id}'."
                    ) from exc
                if "plan_table_seat" in msg or "seat_assignments.seat_index" in msg:
                    raise DomainValidationError(
                        "Seat assignment conflict: two guests cannot occupy the same chair."
                    ) from exc
                raise DomainValidationError(f"Seat assignment constraint violation: {exc}") from exc

            return self._row_to_plan(row)

    def get_plan(
        self, event_id: str, plan_id: str, *, for_update: bool = False
    ) -> Optional[SeatingPlan]:
        with self._read_session() as session:
            stmt = self._apply_for_update(
                select(SeatingPlanRow).where(
                    SeatingPlanRow.event_id == event_id,
                    SeatingPlanRow.plan_id == plan_id,
                ),
                for_update=for_update,
            )
            row = session.scalar(stmt)
            return self._row_to_plan(row) if row else None

    def list_plans(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[SeatingPlan]:
        with self._read_session() as session:
            stmt = (
                select(SeatingPlanRow)
                .where(SeatingPlanRow.event_id == event_id)
                .order_by(SeatingPlanRow.version.asc(), SeatingPlanRow.plan_id.asc())
            )
            return self._paginate_query(
                session, stmt, limit=limit, cursor=cursor, hydrate=self._row_to_plan
            )

    def list_plan_assignments(
        self,
        event_id: str,
        plan_id: str,
        *,
        limit: int = 100,
        cursor: Optional[str] = None,
    ) -> PageResult[SeatAssignment]:
        with self._read_session() as session:
            stmt = (
                select(SeatAssignmentRow)
                .where(
                    SeatAssignmentRow.event_id == event_id,
                    SeatAssignmentRow.plan_id == plan_id,
                )
                .order_by(SeatAssignmentRow.guest_id.asc())
            )
            return self._paginate_query(
                session, stmt, limit=limit, cursor=cursor, hydrate=self._row_to_assignment
            )

    def get_assignment(
        self, event_id: str, plan_id: str, guest_id: str
    ) -> Optional[SeatAssignment]:
        with self._read_session() as session:
            row = session.scalar(
                select(SeatAssignmentRow).where(
                    SeatAssignmentRow.event_id == event_id,
                    SeatAssignmentRow.plan_id == plan_id,
                    SeatAssignmentRow.guest_id == guest_id,
                )
            )
            return self._row_to_assignment(row) if row else None

    def upsert_assignment(self, assignment: SeatAssignment) -> SeatAssignment:
        with self.transaction():
            session = self._active_session()
            plan = session.scalar(
                self._apply_for_update(
                    select(SeatingPlanRow).where(
                        SeatingPlanRow.event_id == assignment.event_id,
                        SeatingPlanRow.plan_id == assignment.plan_id,
                    ),
                    for_update=True,
                )
            )
            if plan is None:
                raise KeyError(
                    f"Plan '{assignment.plan_id}' not found for event '{assignment.event_id}'"
                )
            row = session.scalar(
                select(SeatAssignmentRow).where(
                    SeatAssignmentRow.plan_id == assignment.plan_id,
                    SeatAssignmentRow.guest_id == assignment.guest_id,
                )
            )
            try:
                if row is None:
                    row = SeatAssignmentRow(
                        plan_id=assignment.plan_id,
                        guest_id=assignment.guest_id,
                        event_id=assignment.event_id,
                        table_id=assignment.table_id,
                        seat_index=assignment.seat_index,
                        is_locked=assignment.is_locked,
                        is_manual=assignment.is_manual,
                        changed_from_table_id=assignment.changed_from_table_id,
                        reasons_json=list(assignment.reasons),
                        soft_penalties_json=list(assignment.soft_penalties),
                    )
                    session.add(row)
                else:
                    row.table_id = assignment.table_id
                    row.seat_index = assignment.seat_index
                    row.is_locked = assignment.is_locked
                    row.is_manual = assignment.is_manual
                    row.changed_from_table_id = assignment.changed_from_table_id
                    row.reasons_json = list(assignment.reasons)
                    row.soft_penalties_json = list(assignment.soft_penalties)
                session.flush()
            except IntegrityError as exc:
                raise DomainValidationError(
                    f"Seat assignment constraint violation: {exc}"
                ) from exc

            count = session.scalar(
                select(func.count())
                .select_from(SeatAssignmentRow)
                .where(
                    SeatAssignmentRow.event_id == assignment.event_id,
                    SeatAssignmentRow.plan_id == assignment.plan_id,
                )
            )
            plan.assignment_count = int(count or 0)
            session.flush()
            return self._row_to_assignment(row)

    def delete_plan_assignments_for_table(
        self, event_id: str, table_id: str
    ) -> dict[str, int]:
        removed: dict[str, int] = {}
        with self.transaction():
            session = self._active_session()
            counts = session.execute(
                select(SeatAssignmentRow.plan_id, func.count())
                .where(
                    SeatAssignmentRow.event_id == event_id,
                    SeatAssignmentRow.table_id == table_id,
                )
                .group_by(SeatAssignmentRow.plan_id)
            ).all()
            for plan_id, cnt in counts:
                removed[str(plan_id)] = int(cnt)
            if removed:
                session.execute(
                    delete(SeatAssignmentRow).where(
                        SeatAssignmentRow.event_id == event_id,
                        SeatAssignmentRow.table_id == table_id,
                    )
                )
                session.flush()
                self.recount_plan_assignments(event_id)
        return removed

    def recount_plan_assignments(self, event_id: str) -> None:
        with self.transaction():
            session = self._active_session()
            plan_ids = session.scalars(
                select(SeatingPlanRow.plan_id).where(SeatingPlanRow.event_id == event_id)
            ).all()
            if not plan_ids:
                return
            actual_counts = {
                pid: int(cnt)
                for pid, cnt in session.execute(
                    select(SeatAssignmentRow.plan_id, func.count())
                    .where(SeatAssignmentRow.event_id == event_id)
                    .group_by(SeatAssignmentRow.plan_id)
                ).all()
            }
            for pid in plan_ids:
                session.execute(
                    update(SeatingPlanRow)
                    .where(SeatingPlanRow.plan_id == pid)
                    .values(assignment_count=actual_counts.get(pid, 0))
                )
            session.flush()

    # --- Venue Layout Snapshots ---
    def save_layout_snapshot(self, snapshot: VenueLayoutSnapshot) -> VenueLayoutSnapshot:
        with self.transaction():
            session = self._active_session()
            self._require_event_row(session, snapshot.event_id)
            row = session.get(VenueLayoutSnapshotRow, snapshot.snapshot_id)
            zones_payload = [z.model_dump(mode="json") for z in snapshot.zones]
            fixtures_payload = [f.model_dump(mode="json") for f in snapshot.fixtures]
            tables_payload = [t.model_dump(mode="json") for t in snapshot.tables]
            if row is None:
                row = VenueLayoutSnapshotRow(
                    snapshot_id=snapshot.snapshot_id,
                    event_id=snapshot.event_id,
                    name=snapshot.name,
                    description=snapshot.description,
                    venue_width=snapshot.venue_width,
                    venue_height=snapshot.venue_height,
                    grid_size=snapshot.grid_size,
                    zones_json=zones_payload,
                    fixtures_json=fixtures_payload,
                    tables_json=tables_payload,
                    created_at=_ensure_utc(snapshot.created_at),
                )
                session.add(row)
            else:
                row.name = snapshot.name
                row.description = snapshot.description
                row.venue_width = snapshot.venue_width
                row.venue_height = snapshot.venue_height
                row.grid_size = snapshot.grid_size
                row.zones_json = zones_payload
                row.fixtures_json = fixtures_payload
                row.tables_json = tables_payload
            session.flush()
            return self._row_to_snapshot(row)

    def get_layout_snapshot(
        self, event_id: str, snapshot_id: str
    ) -> Optional[VenueLayoutSnapshot]:
        with self._read_session() as session:
            row = session.scalar(
                select(VenueLayoutSnapshotRow).where(
                    VenueLayoutSnapshotRow.event_id == event_id,
                    VenueLayoutSnapshotRow.snapshot_id == snapshot_id,
                )
            )
            return self._row_to_snapshot(row) if row else None

    def list_layout_snapshots(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[VenueLayoutSnapshot]:
        with self._read_session() as session:
            stmt = (
                select(VenueLayoutSnapshotRow)
                .where(VenueLayoutSnapshotRow.event_id == event_id)
                .order_by(
                    VenueLayoutSnapshotRow.created_at.desc(),
                    VenueLayoutSnapshotRow.snapshot_id.desc(),
                )
            )
            return self._paginate_query(
                session, stmt, limit=limit, cursor=cursor, hydrate=self._row_to_snapshot
            )

    def delete_layout_snapshot(self, event_id: str, snapshot_id: str) -> bool:
        with self.transaction():
            session = self._active_session()
            result = session.execute(
                delete(VenueLayoutSnapshotRow).where(
                    VenueLayoutSnapshotRow.event_id == event_id,
                    VenueLayoutSnapshotRow.snapshot_id == snapshot_id,
                )
            )
            return bool(result.rowcount)

    # --- Audit History ---
    def record_audit_log(self, entry: AuditLogEntry) -> AuditLogEntry:
        with self.transaction():
            session = self._active_session()
            self._require_event_row(session, entry.event_id)
            row = AuditLogRow(
                audit_id=entry.audit_id,
                event_id=entry.event_id,
                entity_type=entry.entity_type,
                entity_id=entry.entity_id,
                action=entry.action,
                actor=entry.actor,
                actor_user_id=entry.actor_user_id,
                summary=entry.summary,
                details_json=dict(entry.details),
                created_at=_ensure_utc(entry.created_at),
            )
            session.add(row)
            session.flush()
            return self._row_to_audit(row)

    def list_audit_logs(
        self,
        event_id: str,
        *,
        limit: int = 100,
        cursor: Optional[str] = None,
        entity_type: Optional[str] = None,
        action: Optional[str] = None,
    ) -> PageResult[AuditLogEntry]:
        with self._read_session() as session:
            stmt = select(AuditLogRow).where(AuditLogRow.event_id == event_id)
            if entity_type:
                stmt = stmt.where(AuditLogRow.entity_type == entity_type)
            if action:
                stmt = stmt.where(AuditLogRow.action == action)
            stmt = stmt.order_by(AuditLogRow.created_at.desc(), AuditLogRow.audit_id.desc())
            return self._paginate_query(
                session, stmt, limit=limit, cursor=cursor, hydrate=self._row_to_audit
            )

    # --- Users & Sessions ---
    @staticmethod
    def _row_to_user(row: UserRow) -> User:
        return User(
            user_id=row.user_id,
            email=row.email,
            display_name=row.display_name,
            is_active=row.is_active,
            created_at=_ensure_utc(row.created_at),
            updated_at=_ensure_utc(row.updated_at),
        )

    @staticmethod
    def _row_to_session(row: UserSessionRow) -> UserSession:
        return UserSession(
            token_hash=row.token_hash,
            user_id=row.user_id,
            user_agent=row.user_agent,
            created_at=_ensure_utc(row.created_at),
            expires_at=_ensure_utc(row.expires_at),
            last_seen_at=_ensure_utc(row.last_seen_at),
            revoked_at=_ensure_utc(row.revoked_at) if row.revoked_at else None,
        )

    def create_user(self, user: User, password_hash: str) -> User:
        with self.transaction():
            session = self._active_session()
            row = UserRow(
                user_id=user.user_id,
                email=user.email,
                email_lower=user.email.lower(),
                display_name=user.display_name,
                password_hash=password_hash,
                is_active=user.is_active,
                created_at=_ensure_utc(user.created_at),
                updated_at=_ensure_utc(user.updated_at),
            )
            session.add(row)
            try:
                session.flush()
            except IntegrityError as exc:
                msg = str(exc).lower()
                if "email_lower" in msg or "unique" in msg:
                    raise ConflictError(f"An account with email '{user.email}' already exists.") from exc
                raise DomainValidationError(f"Invalid user record: {exc}") from exc
            return self._row_to_user(row)

    def get_user(self, user_id: str) -> Optional[User]:
        with self._read_session() as session:
            row = session.get(UserRow, user_id)
            return self._row_to_user(row) if row else None

    def get_user_by_email_with_hash(self, email: str) -> Optional[tuple[User, str]]:
        with self._read_session() as session:
            row = session.scalar(
                select(UserRow).where(UserRow.email_lower == email.strip().lower())
            )
            if row is None:
                return None
            return self._row_to_user(row), row.password_hash

    def create_session(self, session_record: UserSession) -> UserSession:
        with self.transaction():
            session = self._active_session()
            row = UserSessionRow(
                token_hash=session_record.token_hash,
                user_id=session_record.user_id,
                user_agent=session_record.user_agent,
                created_at=_ensure_utc(session_record.created_at),
                expires_at=_ensure_utc(session_record.expires_at),
                last_seen_at=_ensure_utc(session_record.last_seen_at),
                revoked_at=(
                    _ensure_utc(session_record.revoked_at)
                    if session_record.revoked_at
                    else None
                ),
            )
            session.add(row)
            session.flush()
            return self._row_to_session(row)

    def get_active_session(
        self, token_hash: str, *, now: datetime
    ) -> Optional[tuple[UserSession, User]]:
        utc_now = _ensure_utc(now)
        with self._read_session() as session:
            row = session.execute(
                select(UserSessionRow, UserRow)
                .join(UserRow, UserRow.user_id == UserSessionRow.user_id)
                .where(
                    UserSessionRow.token_hash == token_hash,
                    UserSessionRow.revoked_at.is_(None),
                    UserSessionRow.expires_at > utc_now,
                    UserRow.is_active.is_(True),
                )
            ).first()
            if row is None:
                return None
            sess_row, user_row = row
            return self._row_to_session(sess_row), self._row_to_user(user_row)

    def revoke_session(self, token_hash: str, *, revoked_at: datetime) -> bool:
        with self.transaction():
            session = self._active_session()
            result = session.execute(
                update(UserSessionRow)
                .where(
                    UserSessionRow.token_hash == token_hash,
                    UserSessionRow.revoked_at.is_(None),
                )
                .values(revoked_at=_ensure_utc(revoked_at))
            )
            return bool(result.rowcount)

    def revoke_user_sessions(self, user_id: str, *, revoked_at: datetime) -> int:
        with self.transaction():
            session = self._active_session()
            result = session.execute(
                update(UserSessionRow)
                .where(
                    UserSessionRow.user_id == user_id,
                    UserSessionRow.revoked_at.is_(None),
                )
                .values(revoked_at=_ensure_utc(revoked_at))
            )
            return int(result.rowcount or 0)

    # --- Event Membership & Invitations ---
    def list_events_for_user(
        self, user_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[tuple[Event, EventRole]]:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        offset = _decode_cursor(cursor)
        with self._read_session() as session:
            stmt = (
                select(EventRow, EventMemberRow.role)
                .join(EventMemberRow, EventMemberRow.event_id == EventRow.event_id)
                .where(EventMemberRow.user_id == user_id)
                .order_by(EventRow.created_at.asc(), EventRow.event_id.asc())
                .offset(offset)
                .limit(limit + 1)
            )
            rows = session.execute(stmt).all()
            has_more = len(rows) > limit
            page_rows = rows[:limit]
            next_cursor = _encode_cursor(offset + limit) if has_more else None
            return PageResult(
                items=[
                    (self._hydrate_event(session, ev_row), EventRole(role))
                    for ev_row, role in page_rows
                ],
                next_cursor=next_cursor,
                limit=limit,
            )

    def upsert_event_member(self, member: EventMember) -> EventMember:
        with self.transaction():
            session = self._active_session()
            self._require_event_row(session, member.event_id)
            row = session.get(EventMemberRow, (member.event_id, member.user_id))
            if row is None:
                row = EventMemberRow(
                    event_id=member.event_id,
                    user_id=member.user_id,
                    role=member.role.value,
                    invited_by_user_id=member.invited_by_user_id,
                    joined_at=_ensure_utc(member.joined_at),
                )
                session.add(row)
            else:
                row.role = member.role.value
            session.flush()
            user_row = session.get(UserRow, member.user_id)
            return EventMember(
                event_id=row.event_id,
                user_id=row.user_id,
                role=EventRole(row.role),
                email=user_row.email if user_row else member.email,
                display_name=user_row.display_name if user_row else member.display_name,
                invited_by_user_id=row.invited_by_user_id,
                joined_at=_ensure_utc(row.joined_at),
            )

    def get_event_member(self, event_id: str, user_id: str) -> Optional[EventMember]:
        with self._read_session() as session:
            result = session.execute(
                select(EventMemberRow, UserRow)
                .join(UserRow, UserRow.user_id == EventMemberRow.user_id)
                .where(
                    EventMemberRow.event_id == event_id,
                    EventMemberRow.user_id == user_id,
                )
            ).first()
            if result is None:
                return None
            m_row, u_row = result
            return EventMember(
                event_id=m_row.event_id,
                user_id=m_row.user_id,
                role=EventRole(m_row.role),
                email=u_row.email,
                display_name=u_row.display_name,
                invited_by_user_id=m_row.invited_by_user_id,
                joined_at=_ensure_utc(m_row.joined_at),
            )

    def list_event_members(self, event_id: str) -> list[EventMember]:
        with self._read_session() as session:
            rows = session.execute(
                select(EventMemberRow, UserRow)
                .join(UserRow, UserRow.user_id == EventMemberRow.user_id)
                .where(EventMemberRow.event_id == event_id)
                .order_by(EventMemberRow.joined_at.asc(), UserRow.email_lower.asc())
            ).all()
            return [
                EventMember(
                    event_id=m_row.event_id,
                    user_id=m_row.user_id,
                    role=EventRole(m_row.role),
                    email=u_row.email,
                    display_name=u_row.display_name,
                    invited_by_user_id=m_row.invited_by_user_id,
                    joined_at=_ensure_utc(m_row.joined_at),
                )
                for m_row, u_row in rows
            ]

    def delete_event_member(self, event_id: str, user_id: str) -> bool:
        with self.transaction():
            session = self._active_session()
            result = session.execute(
                delete(EventMemberRow).where(
                    EventMemberRow.event_id == event_id,
                    EventMemberRow.user_id == user_id,
                )
            )
            return bool(result.rowcount)

    @staticmethod
    def _hydrate_invitation(
        session: Session, row: EventInvitationRow
    ) -> EventInvitation:
        ev = session.get(EventRow, row.event_id)
        inviter = session.get(UserRow, row.invited_by_user_id)
        return EventInvitation(
            invitation_id=row.invitation_id,
            event_id=row.event_id,
            event_name=ev.name if ev else None,
            email=row.email,
            role=EventRole(row.role),
            invited_by_user_id=row.invited_by_user_id,
            invited_by_name=inviter.display_name if inviter else None,
            status=InvitationStatus(row.status),
            expires_at=_ensure_utc(row.expires_at),
            created_at=_ensure_utc(row.created_at),
            accepted_by_user_id=row.accepted_by_user_id,
            accepted_at=_ensure_utc(row.accepted_at) if row.accepted_at else None,
        )

    def create_invitation(
        self, invitation: EventInvitation, token_hash: str
    ) -> EventInvitation:
        with self.transaction():
            session = self._active_session()
            self._require_event_row(session, invitation.event_id)
            row = EventInvitationRow(
                invitation_id=invitation.invitation_id,
                event_id=invitation.event_id,
                email=invitation.email,
                email_lower=invitation.email.lower(),
                role=invitation.role.value,
                token_hash=token_hash,
                invited_by_user_id=invitation.invited_by_user_id,
                status=invitation.status.value,
                expires_at=_ensure_utc(invitation.expires_at),
                created_at=_ensure_utc(invitation.created_at),
                accepted_by_user_id=invitation.accepted_by_user_id,
                accepted_at=(
                    _ensure_utc(invitation.accepted_at) if invitation.accepted_at else None
                ),
            )
            session.add(row)
            session.flush()
            return self._hydrate_invitation(session, row)

    def get_invitation(
        self, event_id: str, invitation_id: str
    ) -> Optional[EventInvitation]:
        with self._read_session() as session:
            row = session.scalar(
                select(EventInvitationRow).where(
                    EventInvitationRow.event_id == event_id,
                    EventInvitationRow.invitation_id == invitation_id,
                )
            )
            return self._hydrate_invitation(session, row) if row else None

    def get_invitation_by_token_hash(
        self, token_hash: str, *, for_update: bool = False
    ) -> Optional[EventInvitation]:
        with self._read_session() as session:
            stmt = self._apply_for_update(
                select(EventInvitationRow).where(
                    EventInvitationRow.token_hash == token_hash
                ),
                for_update=for_update,
            )
            row = session.scalar(stmt)
            return self._hydrate_invitation(session, row) if row else None

    def update_invitation(self, invitation: EventInvitation) -> EventInvitation:
        with self.transaction():
            session = self._active_session()
            row = session.get(EventInvitationRow, invitation.invitation_id)
            if row is None:
                raise KeyError(f"Invitation '{invitation.invitation_id}' not found")
            row.status = invitation.status.value
            row.accepted_by_user_id = invitation.accepted_by_user_id
            row.accepted_at = (
                _ensure_utc(invitation.accepted_at) if invitation.accepted_at else None
            )
            session.flush()
            return self._hydrate_invitation(session, row)

    def list_event_invitations(self, event_id: str) -> list[EventInvitation]:
        with self._read_session() as session:
            rows = session.scalars(
                select(EventInvitationRow)
                .where(EventInvitationRow.event_id == event_id)
                .order_by(EventInvitationRow.created_at.desc())
            ).all()
            return [self._hydrate_invitation(session, r) for r in rows]

    def list_pending_invitations_for_email(
        self, email: str, *, now: datetime
    ) -> list[EventInvitation]:
        utc_now = _ensure_utc(now)
        with self._read_session() as session:
            rows = session.scalars(
                select(EventInvitationRow)
                .where(
                    EventInvitationRow.email_lower == email.strip().lower(),
                    EventInvitationRow.status == InvitationStatus.PENDING.value,
                    EventInvitationRow.expires_at > utc_now,
                )
                .order_by(EventInvitationRow.created_at.desc())
            ).all()
            return [self._hydrate_invitation(session, r) for r in rows]

    # --- Aggregated Workspace ---
    def get_event_workspace(self, event_id: str) -> Optional[EventWorkspace]:
        with self._read_session() as session:
            event_row = session.scalar(
                select(EventRow).where(EventRow.event_id == event_id)
            )
            if event_row is None:
                return None

            event = self._hydrate_event(session, event_row)
            tables = [
                self._row_to_table(r)
                for r in session.scalars(
                    select(VenueTableRow)
                    .where(VenueTableRow.event_id == event_id)
                    .order_by(VenueTableRow.label.asc(), VenueTableRow.table_id.asc())
                ).all()
            ]
            guests = [
                self._row_to_guest(r)
                for r in session.scalars(
                    select(GuestRow)
                    .where(GuestRow.event_id == event_id)
                    .order_by(GuestRow.name_lower.asc(), GuestRow.guest_id.asc())
                ).all()
            ]
            conflicts = [
                self._row_to_conflict(r)
                for r in session.scalars(
                    select(GuestConflictRow)
                    .where(GuestConflictRow.event_id == event_id)
                    .order_by(
                        GuestConflictRow.guest_a_id.asc(),
                        GuestConflictRow.guest_b_id.asc(),
                        GuestConflictRow.conflict_id.asc(),
                    )
                ).all()
            ]

            active_plan: Optional[SeatingPlan] = None
            active_assignments: list[SeatAssignment] = []
            if event.active_plan_id:
                plan_row = session.scalar(
                    select(SeatingPlanRow).where(
                        SeatingPlanRow.event_id == event_id,
                        SeatingPlanRow.plan_id == event.active_plan_id,
                    )
                )
                if plan_row is not None:
                    active_plan = self._row_to_plan(plan_row)
                    active_assignments = [
                        self._row_to_assignment(r)
                        for r in session.scalars(
                            select(SeatAssignmentRow)
                            .where(
                                SeatAssignmentRow.event_id == event_id,
                                SeatAssignmentRow.plan_id == active_plan.plan_id,
                            )
                            .order_by(SeatAssignmentRow.guest_id.asc())
                        ).all()
                    ]

            return EventWorkspace(
                event=event,
                tables=tables,
                guests=guests,
                conflicts=conflicts,
                active_plan=active_plan,
                active_assignments=active_assignments,
            )
