"""Phase 6 auth, sessions, event ownership, members, invitations, and audit actor_user_id.

Revision ID: 0002_auth_and_collaboration
Revises: 0001_initial_schema
Create Date: 2026-12-19 17:52:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_auth_and_collaboration"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("email_lower", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", name="pk_users"),
        sa.UniqueConstraint("email_lower", name="uq_users_email_lower"),
    )

    op.create_table(
        "user_sessions",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("token_hash", name="pk_user_sessions"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.user_id"],
            ondelete="CASCADE",
            name="fk_user_sessions_user_id_users",
        ),
    )
    op.create_index("ix_user_sessions_user_expires", "user_sessions", ["user_id", "expires_at"])

    op.create_table(
        "event_members",
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("invited_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("event_id", "user_id", name="pk_event_members"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            ondelete="CASCADE",
            name="fk_event_members_event_id_events",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.user_id"],
            ondelete="CASCADE",
            name="fk_event_members_user_id_users",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"],
            ["users.user_id"],
            ondelete="SET NULL",
            name="fk_event_members_invited_by_user_id_users",
        ),
        sa.CheckConstraint(
            "role IN ('owner', 'admin', 'planner', 'viewer')",
            name="role_valid",
        ),
    )
    op.create_index("ix_event_members_user_event", "event_members", ["user_id", "event_id"])

    op.create_table(
        "event_invitations",
        sa.Column("invitation_id", sa.String(length=36), nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("email_lower", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("invited_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("invitation_id", name="pk_event_invitations"),
        sa.UniqueConstraint("token_hash", name="uq_event_invitations_token_hash"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.event_id"],
            ondelete="CASCADE",
            name="fk_event_invitations_event_id_events",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"],
            ["users.user_id"],
            ondelete="CASCADE",
            name="fk_event_invitations_invited_by_user_id_users",
        ),
        sa.ForeignKeyConstraint(
            ["accepted_by_user_id"],
            ["users.user_id"],
            ondelete="SET NULL",
            name="fk_event_invitations_accepted_by_user_id_users",
        ),
        sa.CheckConstraint(
            "role IN ('admin', 'planner', 'viewer')",
            name="role_valid",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'revoked', 'expired')",
            name="status_valid",
        ),
    )
    op.create_index(
        "ix_event_invitations_event_status_created",
        "event_invitations",
        ["event_id", "status", "created_at"],
    )
    op.create_index(
        "ix_event_invitations_email_status",
        "event_invitations",
        ["email_lower", "status"],
    )

    with op.batch_alter_table("events") as batch_op:
        batch_op.add_column(sa.Column("owner_user_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_events_owner_user_id_users",
            "users",
            ["owner_user_id"],
            ["user_id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("audit_logs") as batch_op:
        batch_op.add_column(sa.Column("actor_user_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_audit_logs_actor_user_id_users",
            "users",
            ["actor_user_id"],
            ["user_id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("audit_logs") as batch_op:
        batch_op.drop_constraint("fk_audit_logs_actor_user_id_users", type_="foreignkey")
        batch_op.drop_column("actor_user_id")

    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_constraint("fk_events_owner_user_id_users", type_="foreignkey")
        batch_op.drop_column("owner_user_id")

    op.drop_index("ix_event_invitations_email_status", table_name="event_invitations")
    op.drop_index("ix_event_invitations_event_status_created", table_name="event_invitations")
    op.drop_table("event_invitations")

    op.drop_index("ix_event_members_user_event", table_name="event_members")
    op.drop_table("event_members")

    op.drop_index("ix_user_sessions_user_expires", table_name="user_sessions")
    op.drop_table("user_sessions")

    op.drop_table("users")
