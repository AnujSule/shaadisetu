"""SQLAlchemy 2.x relational schema for ShaadiSetu (PostgreSQL & SQLite compatible)."""

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Consistent naming convention ensures deterministic Alembic migrations on all dialects.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class UTCDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC DateTime that preserves UTC tzinfo across SQLite & PostgreSQL."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: Optional[datetime], dialect: Any) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(
        self, value: Optional[datetime], dialect: Any
    ) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class EventRow(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("venue_width >= 200 AND venue_width <= 5000", name="venue_width_range"),
        CheckConstraint("venue_height >= 200 AND venue_height <= 5000", name="venue_height_range"),
        CheckConstraint("grid_size >= 1 AND grid_size <= 200", name="grid_size_range"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_events_created_at_event_id", "created_at", "event_id"),
    )

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    date: Mapped[str] = mapped_column(String(10), nullable=False)
    venue_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False, default="draft")
    owner_user_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="SET NULL", name="fk_events_owner_user_id_users"),
        nullable=True,
    )
    active_plan_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey(
            "seating_plans.plan_id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_events_active_plan_id_seating_plans",
        ),
        nullable=True,
    )
    venue_width: Mapped[float] = mapped_column(Float, nullable=False, default=1200.0)
    venue_height: Mapped[float] = mapped_column(Float, nullable=False, default=820.0)
    grid_size: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class VenueZoneRow(Base):
    __tablename__ = "venue_zones"
    __table_args__ = (
        CheckConstraint("x >= 0 AND x <= 5000", name="x_range"),
        CheckConstraint("y >= 0 AND y <= 5000", name="y_range"),
        CheckConstraint("width > 0 AND width <= 5000", name="width_range"),
        CheckConstraint("height > 0 AND height <= 5000", name="height_range"),
        Index("ix_venue_zones_event_position", "event_id", "position"),
    )

    event_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("events.event_id", ondelete="CASCADE"),
        primary_key=True,
    )
    zone_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_warm: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    near_draught: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    near_stage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_accessible_route: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    x: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    y: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    width: Mapped[float] = mapped_column(Float, nullable=False, default=200.0)
    height: Mapped[float] = mapped_column(Float, nullable=False, default=200.0)


class VenueFixtureRow(Base):
    __tablename__ = "venue_fixtures"
    __table_args__ = (
        CheckConstraint("x >= 0 AND x <= 5000", name="x_range"),
        CheckConstraint("y >= 0 AND y <= 5000", name="y_range"),
        CheckConstraint("width > 0 AND width <= 5000", name="width_range"),
        CheckConstraint("height > 0 AND height <= 5000", name="height_range"),
        CheckConstraint("rotation_deg >= 0 AND rotation_deg < 360", name="rotation_range"),
        Index("ix_venue_fixtures_event_position", "event_id", "position"),
    )

    event_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("events.event_id", ondelete="CASCADE"),
        primary_key=True,
    )
    fixture_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    x: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    y: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    width: Mapped[float] = mapped_column(Float, nullable=False, default=120.0)
    height: Mapped[float] = mapped_column(Float, nullable=False, default=120.0)
    rotation_deg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_blocking: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class VenueTableRow(Base):
    __tablename__ = "venue_tables"
    __table_args__ = (
        UniqueConstraint("event_id", "table_id", name="uq_venue_tables_event_table"),
        UniqueConstraint("event_id", "label_lower", name="uq_venue_tables_event_label_lower"),
        ForeignKeyConstraint(
            ["event_id", "zone_id"],
            ["venue_zones.event_id", "venue_zones.zone_id"],
            ondelete="RESTRICT",
            name="fk_venue_tables_event_zone",
        ),
        CheckConstraint("capacity >= 1 AND capacity <= 24", name="capacity_range"),
        CheckConstraint("vip_priority >= 0 AND vip_priority <= 10", name="vip_priority_range"),
        CheckConstraint("rotation_deg >= 0 AND rotation_deg < 360", name="rotation_range"),
        CheckConstraint("width > 0 AND width <= 2000", name="width_range"),
        CheckConstraint("height > 0 AND height <= 2000", name="height_range"),
        Index("ix_venue_tables_event_label_id", "event_id", "label", "table_id"),
        Index("ix_venue_tables_event_zone", "event_id", "zone_id"),
    )

    table_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("events.event_id", ondelete="CASCADE"),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    label_lower: Mapped[str] = mapped_column(String(255), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    shape: Mapped[str] = mapped_column(String(16), nullable=False, default="round")
    x: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    y: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    width: Mapped[float] = mapped_column(Float, nullable=False)
    height: Mapped[float] = mapped_column(Float, nullable=False)
    rotation_deg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False, default="standard")
    zone_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    is_wheelchair_accessible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_warm_comfort: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    away_from_draughts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    vip_priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class GuestRow(Base):
    __tablename__ = "guests"
    __table_args__ = (
        UniqueConstraint("event_id", "guest_id", name="uq_guests_event_guest"),
        CheckConstraint("vip_tier >= 0 AND vip_tier <= 3", name="vip_tier_range"),
        Index("ix_guests_event_name_lower_id", "event_id", "name_lower", "guest_id"),
        Index("ix_guests_event_rsvp", "event_id", "rsvp_status"),
        Index("ix_guests_event_group", "event_id", "group_id"),
        Index("ix_guests_event_side", "event_id", "side"),
        Index("ix_guests_event_wheelchair", "event_id", "needs_wheelchair"),
    )

    guest_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("events.event_id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    name_lower: Mapped[str] = mapped_column(String(255), nullable=False)
    side: Mapped[str] = mapped_column(String(16), nullable=False, default="mutual")
    group_id: Mapped[str] = mapped_column(String(255), nullable=False)
    rsvp_status: Mapped[str] = mapped_column(String(16), nullable=False, default="confirmed")
    is_elderly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    needs_wheelchair: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    vip_tier: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    meal_tag: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class GuestConflictRow(Base):
    __tablename__ = "guest_conflicts"
    __table_args__ = (
        UniqueConstraint("event_id", "guest_a_id", "guest_b_id", name="uq_guest_conflicts_event_pair"),
        CheckConstraint("guest_a_id < guest_b_id", name="canonical_pair_order"),
        ForeignKeyConstraint(
            ["event_id", "guest_a_id"],
            ["guests.event_id", "guests.guest_id"],
            ondelete="CASCADE",
            name="fk_guest_conflicts_event_guest_a",
        ),
        ForeignKeyConstraint(
            ["event_id", "guest_b_id"],
            ["guests.event_id", "guests.guest_id"],
            ondelete="CASCADE",
            name="fk_guest_conflicts_event_guest_b",
        ),
        Index(
            "ix_guest_conflicts_event_pair_id",
            "event_id",
            "guest_a_id",
            "guest_b_id",
            "conflict_id",
        ),
    )

    conflict_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("events.event_id", ondelete="CASCADE"),
        nullable=False,
    )
    guest_a_id: Mapped[str] = mapped_column(String(36), nullable=False)
    guest_b_id: Mapped[str] = mapped_column(String(36), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class SeatingPlanRow(Base):
    __tablename__ = "seating_plans"
    __table_args__ = (
        UniqueConstraint("event_id", "plan_id", name="uq_seating_plans_event_plan"),
        UniqueConstraint("event_id", "version", name="uq_seating_plans_event_version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint(
            "satisfaction_pct >= 0 AND satisfaction_pct <= 100",
            name="satisfaction_range",
        ),
        CheckConstraint("churn_count >= 0", name="churn_non_negative"),
        CheckConstraint("assignment_count >= 0", name="assignment_count_non_negative"),
        Index("ix_seating_plans_event_version_id", "event_id", "version", "plan_id"),
    )

    plan_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("events.event_id", ondelete="CASCADE"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    baseline_plan_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    baseline_revision: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    trigger: Mapped[str] = mapped_column(String(32), nullable=False, default="initial")
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    objective_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    satisfaction_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    churn_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    assignment_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metrics_json: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False, default=dict)
    diagnostics_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class SeatAssignmentRow(Base):
    __tablename__ = "seat_assignments"
    __table_args__ = (
        UniqueConstraint("plan_id", "table_id", "seat_index", name="uq_seat_assignments_plan_table_seat"),
        CheckConstraint("seat_index >= 0", name="seat_index_non_negative"),
        ForeignKeyConstraint(
            ["event_id", "plan_id"],
            ["seating_plans.event_id", "seating_plans.plan_id"],
            ondelete="CASCADE",
            name="fk_seat_assignments_event_plan",
        ),
        ForeignKeyConstraint(
            ["event_id", "guest_id"],
            ["guests.event_id", "guests.guest_id"],
            ondelete="CASCADE",
            name="fk_seat_assignments_event_guest",
        ),
        ForeignKeyConstraint(
            ["event_id", "table_id"],
            ["venue_tables.event_id", "venue_tables.table_id"],
            ondelete="RESTRICT",
            name="fk_seat_assignments_event_table",
        ),
        Index("ix_seat_assignments_event_plan_guest", "event_id", "plan_id", "guest_id"),
        Index("ix_seat_assignments_event_table", "event_id", "table_id"),
        Index("ix_seat_assignments_plan_table", "plan_id", "table_id"),
    )

    plan_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    guest_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36), nullable=False)
    table_id: Mapped[str] = mapped_column(String(36), nullable=False)
    seat_index: Mapped[int] = mapped_column(Integer, nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_manual: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    changed_from_table_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    reasons_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    soft_penalties_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)


class VenueLayoutSnapshotRow(Base):
    __tablename__ = "venue_layout_snapshots"
    __table_args__ = (
        CheckConstraint("venue_width >= 200 AND venue_width <= 5000", name="venue_width_range"),
        CheckConstraint("venue_height >= 200 AND venue_height <= 5000", name="venue_height_range"),
        CheckConstraint("grid_size >= 1 AND grid_size <= 200", name="grid_size_range"),
        Index(
            "ix_venue_layout_snapshots_event_created_id",
            "event_id",
            "created_at",
            "snapshot_id",
        ),
    )

    snapshot_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("events.event_id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    venue_width: Mapped[float] = mapped_column(Float, nullable=False, default=1200.0)
    venue_height: Mapped[float] = mapped_column(Float, nullable=False, default=820.0)
    grid_size: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)
    zones_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    fixtures_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    tables_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class AuditLogRow(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_event_created_id", "event_id", "created_at", "audit_id"),
        Index("ix_audit_logs_event_entity", "event_id", "entity_type", "entity_id"),
    )

    audit_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("events.event_id", ondelete="CASCADE"),
        nullable=False,
    )
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    actor_user_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="SET NULL", name="fk_audit_logs_actor_user_id_users"),
        nullable=True,
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class UserRow(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email_lower", name="uq_users_email_lower"),
    )

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    email_lower: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class UserSessionRow(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        Index("ix_user_sessions_user_expires", "user_id", "expires_at"),
    )

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="CASCADE", name="fk_user_sessions_user_id_users"),
        nullable=False,
    )
    user_agent: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)


class EventMemberRow(Base):
    __tablename__ = "event_members"
    __table_args__ = (
        CheckConstraint(
            "role IN ('owner', 'admin', 'planner', 'viewer')",
            name="role_valid",
        ),
        Index("ix_event_members_user_event", "user_id", "event_id"),
    )

    event_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("events.event_id", ondelete="CASCADE", name="fk_event_members_event_id_events"),
        primary_key=True,
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="CASCADE", name="fk_event_members_user_id_users"),
        primary_key=True,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    invited_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey(
            "users.user_id",
            ondelete="SET NULL",
            name="fk_event_members_invited_by_user_id_users",
        ),
        nullable=True,
    )
    joined_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class EventInvitationRow(Base):
    __tablename__ = "event_invitations"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_event_invitations_token_hash"),
        CheckConstraint(
            "role IN ('admin', 'planner', 'viewer')",
            name="role_valid",
        ),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'revoked', 'expired')",
            name="status_valid",
        ),
        Index(
            "ix_event_invitations_event_status_created",
            "event_id",
            "status",
            "created_at",
        ),
        Index("ix_event_invitations_email_status", "email_lower", "status"),
    )

    invitation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "events.event_id",
            ondelete="CASCADE",
            name="fk_event_invitations_event_id_events",
        ),
        nullable=False,
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    email_lower: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    invited_by_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "users.user_id",
            ondelete="CASCADE",
            name="fk_event_invitations_invited_by_user_id_users",
        ),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    accepted_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey(
            "users.user_id",
            ondelete="SET NULL",
            name="fk_event_invitations_accepted_by_user_id_users",
        ),
        nullable=True,
    )
    accepted_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
