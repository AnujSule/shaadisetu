"""Initial relational schema for ShaadiSetu (Phase 5).

Creates normalized tables for events, venue zones, venue fixtures, venue tables,
guests, symmetric guest conflicts, seating plans, individual seat assignments,
venue layout snapshots, and immutable audit logs with composite foreign keys,
uniqueness guarantees, check constraints, and query/pagination indexes.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-19 17:35:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    dialect = op.get_bind().dialect.name

    event_constraints: list[sa.SchemaItem] = [
        sa.PrimaryKeyConstraint("event_id", name="pk_events"),
        sa.CheckConstraint(
            "venue_width >= 200 AND venue_width <= 5000",
            name="venue_width_range",
        ),
        sa.CheckConstraint(
            "venue_height >= 200 AND venue_height <= 5000",
            name="venue_height_range",
        ),
        sa.CheckConstraint(
            "grid_size >= 1 AND grid_size <= 200",
            name="grid_size_range",
        ),
        sa.CheckConstraint("version >= 1", name="version_positive"),
    ]
    if dialect == "sqlite":
        event_constraints.append(
            sa.ForeignKeyConstraint(
                ["active_plan_id"],
                ["seating_plans.plan_id"],
                ondelete="SET NULL",
                name="fk_events_active_plan_id_seating_plans",
            )
        )

    op.create_table(
        "events",
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("date", sa.String(length=10), nullable=False),
        sa.Column("venue_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False, server_default="draft"),
        sa.Column("active_plan_id", sa.String(length=36), nullable=True),
        sa.Column("venue_width", sa.Float(), nullable=False, server_default="1200.0"),
        sa.Column("venue_height", sa.Float(), nullable=False, server_default="820.0"),
        sa.Column("grid_size", sa.Float(), nullable=False, server_default="10.0"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        *event_constraints,
    )
    op.create_index("ix_events_created_at_event_id", "events", ["created_at", "event_id"])

    op.create_table(
        "venue_zones",
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("zone_id", sa.String(length=128), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("is_warm", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("near_draught", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("near_stage", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_accessible_route", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("x", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("y", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("width", sa.Float(), nullable=False, server_default="200.0"),
        sa.Column("height", sa.Float(), nullable=False, server_default="200.0"),
        sa.PrimaryKeyConstraint("event_id", "zone_id", name="pk_venue_zones"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            ondelete="CASCADE",
            name="fk_venue_zones_event_id_events",
        ),
        sa.CheckConstraint("x >= 0 AND x <= 5000", name="x_range"),
        sa.CheckConstraint("y >= 0 AND y <= 5000", name="y_range"),
        sa.CheckConstraint("width > 0 AND width <= 5000", name="width_range"),
        sa.CheckConstraint("height > 0 AND height <= 5000", name="height_range"),
    )
    op.create_index("ix_venue_zones_event_position", "venue_zones", ["event_id", "position"])

    op.create_table(
        "venue_fixtures",
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("fixture_id", sa.String(length=128), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("x", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("y", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("width", sa.Float(), nullable=False, server_default="120.0"),
        sa.Column("height", sa.Float(), nullable=False, server_default="120.0"),
        sa.Column("rotation_deg", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("is_blocking", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("event_id", "fixture_id", name="pk_venue_fixtures"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            ondelete="CASCADE",
            name="fk_venue_fixtures_event_id_events",
        ),
        sa.CheckConstraint("x >= 0 AND x <= 5000", name="x_range"),
        sa.CheckConstraint("y >= 0 AND y <= 5000", name="y_range"),
        sa.CheckConstraint("width > 0 AND width <= 5000", name="width_range"),
        sa.CheckConstraint("height > 0 AND height <= 5000", name="height_range"),
        sa.CheckConstraint(
            "rotation_deg >= 0 AND rotation_deg < 360",
            name="rotation_range",
        ),
    )
    op.create_index("ix_venue_fixtures_event_position", "venue_fixtures", ["event_id", "position"])

    op.create_table(
        "venue_tables",
        sa.Column("table_id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("label_lower", sa.String(length=255), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("shape", sa.String(length=16), nullable=False, server_default="round"),
        sa.Column("x", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("y", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("width", sa.Float(), nullable=False),
        sa.Column("height", sa.Float(), nullable=False),
        sa.Column("rotation_deg", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("purpose", sa.String(length=32), nullable=False, server_default="standard"),
        sa.Column("zone_id", sa.String(length=128), nullable=True),
        sa.Column(
            "is_wheelchair_accessible",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("is_warm_comfort", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("away_from_draughts", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("vip_priority", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("table_id", name="pk_venue_tables"),
        sa.UniqueConstraint("event_id", "table_id", name="uq_venue_tables_event_table"),
        sa.UniqueConstraint(
            "event_id", "label_lower", name="uq_venue_tables_event_label_lower"
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            ondelete="CASCADE",
            name="fk_venue_tables_event_id_events",
        ),
        sa.ForeignKeyConstraint(
            ["event_id", "zone_id"],
            ["venue_zones.event_id", "venue_zones.zone_id"],
            ondelete="RESTRICT",
            name="fk_venue_tables_event_zone",
        ),
        sa.CheckConstraint(
            "capacity >= 1 AND capacity <= 24", name="capacity_range"
        ),
        sa.CheckConstraint(
            "vip_priority >= 0 AND vip_priority <= 10",
            name="vip_priority_range",
        ),
        sa.CheckConstraint(
            "rotation_deg >= 0 AND rotation_deg < 360",
            name="rotation_range",
        ),
        sa.CheckConstraint("width > 0 AND width <= 2000", name="width_range"),
        sa.CheckConstraint("height > 0 AND height <= 2000", name="height_range"),
    )
    op.create_index(
        "ix_venue_tables_event_label_id", "venue_tables", ["event_id", "label", "table_id"]
    )
    op.create_index("ix_venue_tables_event_zone", "venue_tables", ["event_id", "zone_id"])

    op.create_table(
        "guests",
        sa.Column("guest_id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("name_lower", sa.String(length=255), nullable=False),
        sa.Column("side", sa.String(length=16), nullable=False, server_default="mutual"),
        sa.Column("group_id", sa.String(length=255), nullable=False),
        sa.Column("rsvp_status", sa.String(length=16), nullable=False, server_default="confirmed"),
        sa.Column("is_elderly", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("needs_wheelchair", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("vip_tier", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("meal_tag", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("guest_id", name="pk_guests"),
        sa.UniqueConstraint("event_id", "guest_id", name="uq_guests_event_guest"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            ondelete="CASCADE",
            name="fk_guests_event_id_events",
        ),
        sa.CheckConstraint("vip_tier >= 0 AND vip_tier <= 3", name="vip_tier_range"),
    )
    op.create_index(
        "ix_guests_event_name_lower_id", "guests", ["event_id", "name_lower", "guest_id"]
    )
    op.create_index("ix_guests_event_rsvp", "guests", ["event_id", "rsvp_status"])
    op.create_index("ix_guests_event_group", "guests", ["event_id", "group_id"])
    op.create_index("ix_guests_event_side", "guests", ["event_id", "side"])
    op.create_index("ix_guests_event_wheelchair", "guests", ["event_id", "needs_wheelchair"])

    op.create_table(
        "guest_conflicts",
        sa.Column("conflict_id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("guest_a_id", sa.String(length=36), nullable=False),
        sa.Column("guest_b_id", sa.String(length=36), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("conflict_id", name="pk_guest_conflicts"),
        sa.UniqueConstraint(
            "event_id", "guest_a_id", "guest_b_id", name="uq_guest_conflicts_event_pair"
        ),
        sa.CheckConstraint(
            "guest_a_id < guest_b_id", name="canonical_pair_order"
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            ondelete="CASCADE",
            name="fk_guest_conflicts_event_id_events",
        ),
        sa.ForeignKeyConstraint(
            ["event_id", "guest_a_id"],
            ["guests.event_id", "guests.guest_id"],
            ondelete="CASCADE",
            name="fk_guest_conflicts_event_guest_a",
        ),
        sa.ForeignKeyConstraint(
            ["event_id", "guest_b_id"],
            ["guests.event_id", "guests.guest_id"],
            ondelete="CASCADE",
            name="fk_guest_conflicts_event_guest_b",
        ),
    )
    op.create_index(
        "ix_guest_conflicts_event_pair_id",
        "guest_conflicts",
        ["event_id", "guest_a_id", "guest_b_id", "conflict_id"],
    )

    op.create_table(
        "seating_plans",
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("baseline_plan_id", sa.String(length=36), nullable=True),
        sa.Column("baseline_revision", sa.Integer(), nullable=True),
        sa.Column("trigger", sa.String(length=32), nullable=False, server_default="initial"),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("objective_score", sa.Float(), nullable=True),
        sa.Column("satisfaction_pct", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("churn_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("assignment_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("diagnostics_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("plan_id", name="pk_seating_plans"),
        sa.UniqueConstraint("event_id", "plan_id", name="uq_seating_plans_event_plan"),
        sa.UniqueConstraint("event_id", "version", name="uq_seating_plans_event_version"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            ondelete="CASCADE",
            name="fk_seating_plans_event_id_events",
        ),
        sa.CheckConstraint("version >= 1", name="version_positive"),
        sa.CheckConstraint("revision >= 1", name="revision_positive"),
        sa.CheckConstraint(
            "satisfaction_pct >= 0 AND satisfaction_pct <= 100",
            name="satisfaction_range",
        ),
        sa.CheckConstraint("churn_count >= 0", name="churn_non_negative"),
        sa.CheckConstraint(
            "assignment_count >= 0", name="assignment_count_non_negative"
        ),
    )
    op.create_index(
        "ix_seating_plans_event_version_id",
        "seating_plans",
        ["event_id", "version", "plan_id"],
    )

    if dialect != "sqlite":
        op.create_foreign_key(
            "fk_events_active_plan_id_seating_plans",
            "events",
            "seating_plans",
            ["active_plan_id"],
            ["plan_id"],
            ondelete="SET NULL",
        )

    op.create_table(
        "seat_assignments",
        sa.Column("plan_id", sa.String(length=36), nullable=False),
        sa.Column("guest_id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("table_id", sa.String(length=36), nullable=False),
        sa.Column("seat_index", sa.Integer(), nullable=False),
        sa.Column("is_locked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_manual", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("changed_from_table_id", sa.String(length=36), nullable=True),
        sa.Column("reasons_json", sa.JSON(), nullable=False),
        sa.Column("soft_penalties_json", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("plan_id", "guest_id", name="pk_seat_assignments"),
        sa.UniqueConstraint(
            "plan_id", "table_id", "seat_index", name="uq_seat_assignments_plan_table_seat"
        ),
        sa.CheckConstraint("seat_index >= 0", name="seat_index_non_negative"),
        sa.ForeignKeyConstraint(
            ["event_id", "plan_id"],
            ["seating_plans.event_id", "seating_plans.plan_id"],
            ondelete="CASCADE",
            name="fk_seat_assignments_event_plan",
        ),
        sa.ForeignKeyConstraint(
            ["event_id", "guest_id"],
            ["guests.event_id", "guests.guest_id"],
            ondelete="CASCADE",
            name="fk_seat_assignments_event_guest",
        ),
        sa.ForeignKeyConstraint(
            ["event_id", "table_id"],
            ["venue_tables.event_id", "venue_tables.table_id"],
            ondelete="RESTRICT",
            name="fk_seat_assignments_event_table",
        ),
    )
    op.create_index(
        "ix_seat_assignments_event_plan_guest",
        "seat_assignments",
        ["event_id", "plan_id", "guest_id"],
    )
    op.create_index("ix_seat_assignments_event_table", "seat_assignments", ["event_id", "table_id"])
    op.create_index("ix_seat_assignments_plan_table", "seat_assignments", ["plan_id", "table_id"])

    op.create_table(
        "venue_layout_snapshots",
        sa.Column("snapshot_id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("venue_width", sa.Float(), nullable=False, server_default="1200.0"),
        sa.Column("venue_height", sa.Float(), nullable=False, server_default="820.0"),
        sa.Column("grid_size", sa.Float(), nullable=False, server_default="10.0"),
        sa.Column("zones_json", sa.JSON(), nullable=False),
        sa.Column("fixtures_json", sa.JSON(), nullable=False),
        sa.Column("tables_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("snapshot_id", name="pk_venue_layout_snapshots"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            ondelete="CASCADE",
            name="fk_venue_layout_snapshots_event_id_events",
        ),
        sa.CheckConstraint(
            "venue_width >= 200 AND venue_width <= 5000",
            name="venue_width_range",
        ),
        sa.CheckConstraint(
            "venue_height >= 200 AND venue_height <= 5000",
            name="venue_height_range",
        ),
        sa.CheckConstraint(
            "grid_size >= 1 AND grid_size <= 200",
            name="grid_size_range",
        ),
    )
    op.create_index(
        "ix_venue_layout_snapshots_event_created_id",
        "venue_layout_snapshots",
        ["event_id", "created_at", "snapshot_id"],
    )

    op.create_table(
        "audit_logs",
        sa.Column("audit_id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=128), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=False, server_default="system"),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("audit_id", name="pk_audit_logs"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            ondelete="CASCADE",
            name="fk_audit_logs_event_id_events",
        ),
    )
    op.create_index(
        "ix_audit_logs_event_created_id", "audit_logs", ["event_id", "created_at", "audit_id"]
    )
    op.create_index(
        "ix_audit_logs_event_entity", "audit_logs", ["event_id", "entity_type", "entity_id"]
    )


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect != "sqlite":
        op.drop_constraint("fk_events_active_plan_id_seating_plans", "events", type_="foreignkey")

    op.drop_index("ix_audit_logs_event_entity", table_name="audit_logs")
    op.drop_index("ix_audit_logs_event_created_id", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index(
        "ix_venue_layout_snapshots_event_created_id", table_name="venue_layout_snapshots"
    )
    op.drop_table("venue_layout_snapshots")

    op.drop_index("ix_seat_assignments_plan_table", table_name="seat_assignments")
    op.drop_index("ix_seat_assignments_event_table", table_name="seat_assignments")
    op.drop_index("ix_seat_assignments_event_plan_guest", table_name="seat_assignments")
    op.drop_table("seat_assignments")

    op.drop_index("ix_seating_plans_event_version_id", table_name="seating_plans")
    op.drop_table("seating_plans")

    op.drop_index("ix_guest_conflicts_event_pair_id", table_name="guest_conflicts")
    op.drop_table("guest_conflicts")

    op.drop_index("ix_guests_event_wheelchair", table_name="guests")
    op.drop_index("ix_guests_event_side", table_name="guests")
    op.drop_index("ix_guests_event_group", table_name="guests")
    op.drop_index("ix_guests_event_rsvp", table_name="guests")
    op.drop_index("ix_guests_event_name_lower_id", table_name="guests")
    op.drop_table("guests")

    op.drop_index("ix_venue_tables_event_zone", table_name="venue_tables")
    op.drop_index("ix_venue_tables_event_label_id", table_name="venue_tables")
    op.drop_table("venue_tables")

    op.drop_index("ix_venue_fixtures_event_position", table_name="venue_fixtures")
    op.drop_table("venue_fixtures")

    op.drop_index("ix_venue_zones_event_position", table_name="venue_zones")
    op.drop_table("venue_zones")

    op.drop_index("ix_events_created_at_event_id", table_name="events")
    op.drop_table("events")
