"""Phase 1 secure core: per-device sessions, emergency stop, audit chain,
approval session binding.

Revision ID: 20261223_phase1_secure_core
Revises: 20261222_approval_refresh
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261223_phase1_secure_core"
down_revision: Union[str, Sequence[str], None] = "20261222_approval_refresh"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("device_label", sa.String(length=128), nullable=True),
        sa.Column("platform", sa.String(length=64), nullable=True),
        sa.Column("refresh_token_hash", sa.String(length=128), nullable=True),
        sa.Column("prev_refresh_token_hash", sa.String(length=128), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("ix_user_sessions_refresh_token_hash", "user_sessions",
                    ["refresh_token_hash"])
    op.create_index("ix_user_sessions_prev_refresh_token_hash", "user_sessions",
                    ["prev_refresh_token_hash"])
    op.add_column("users", sa.Column(
        "execution_halted", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("audit_events", sa.Column("prev_hash", sa.String(length=64), nullable=True))
    op.add_column("audit_events", sa.Column("event_hash", sa.String(length=64), nullable=True))
    op.create_index("ix_audit_events_event_hash", "audit_events", ["event_hash"])
    with op.batch_alter_table("approval_requests") as batch:
        batch.add_column(sa.Column("session_id", sa.UUID(), nullable=True))
        batch.create_foreign_key("fk_approval_session", "user_sessions",
                                 ["session_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    with op.batch_alter_table("approval_requests") as batch:
        batch.drop_constraint("fk_approval_session", type_="foreignkey")
        batch.drop_column("session_id")
    op.drop_index("ix_audit_events_event_hash", table_name="audit_events")
    op.drop_column("audit_events", "event_hash")
    op.drop_column("audit_events", "prev_hash")
    op.drop_column("users", "execution_halted")
    op.drop_index("ix_user_sessions_prev_refresh_token_hash", table_name="user_sessions")
    op.drop_index("ix_user_sessions_refresh_token_hash", table_name="user_sessions")
    op.drop_index("ix_user_sessions_user_id", table_name="user_sessions")
    op.drop_table("user_sessions")
