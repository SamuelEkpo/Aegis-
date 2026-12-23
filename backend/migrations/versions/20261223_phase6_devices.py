"""Phase 6 device ecosystem: pairing, commands, handoff, notifications,
execution jobs. Only hashes stored for codes/credentials/fingerprints.

Revision ID: 20261223_phase6_devices
Revises: 20261223_phase5_memory
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261223_phase6_devices"
down_revision: Union[str, Sequence[str], None] = "20261223_phase5_memory"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("devices") as batch:
        batch.add_column(sa.Column("fingerprint_hash", sa.String(64),
                                   nullable=True))
        batch.add_column(sa.Column("trust_level", sa.String(16),
                                   nullable=False, server_default="registered"))
        batch.add_column(sa.Column("permissions", sa.JSON(), nullable=False,
                                   server_default="[]"))
        batch.add_column(sa.Column("credential_hash", sa.String(64),
                                   nullable=True))
        batch.add_column(sa.Column("credential_expires_at",
                                   sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("paired_at", sa.DateTime(timezone=True),
                                   nullable=True))
        batch.add_column(sa.Column("revoked_at", sa.DateTime(timezone=True),
                                   nullable=True))
        batch.add_column(sa.Column("app_version", sa.String(64), nullable=True))
        batch.add_column(sa.Column("battery_percent", sa.Integer(),
                                   nullable=True))
    op.create_index("ix_devices_fingerprint_hash", "devices",
                    ["fingerprint_hash"])
    op.create_index("ix_devices_credential_hash", "devices",
                    ["credential_hash"])

    op.create_table(
        "pairing_codes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("platform", sa.String(64), nullable=True),
        sa.Column("permissions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("trust_level", sa.String(16), nullable=False,
                  server_default="paired"),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="pending"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("device_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"],
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code_hash"),
    )
    op.create_index("ix_pairing_codes_user_id", "pairing_codes", ["user_id"])
    op.create_index("ix_pairing_codes_code_hash", "pairing_codes", ["code_hash"])

    op.create_table(
        "code_attempts",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("ip_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_code_attempts_kind_ip_created", "code_attempts",
                    ["kind", "ip_hash", "created_at"])
    op.create_index("ix_code_attempts_ip_hash", "code_attempts", ["ip_hash"])

    op.create_table(
        "device_commands",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("device_id", sa.UUID(), nullable=False),
        sa.Column("command_type", sa.String(32), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("risk_level", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="queued"),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"],
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "idempotency_key",
                            name="uq_device_command_user_idem"),
    )
    op.create_index("ix_device_commands_device_status", "device_commands",
                    ["device_id", "status"])
    op.create_index("ix_device_commands_user_id", "device_commands", ["user_id"])

    op.create_table(
        "session_handoffs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("source_platform", sa.String(16), nullable=False),
        sa.Column("target_platform", sa.String(16), nullable=False),
        sa.Column("source_session_id", sa.UUID(), nullable=True),
        sa.Column("conversation_id", sa.UUID(), nullable=True),
        sa.Column("task_id", sa.UUID(), nullable=True),
        sa.Column("context", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="pending"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("redeemed_session_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"],
                                ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["task_id"], ["agent_tasks.id"],
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code_hash"),
    )
    op.create_index("ix_session_handoffs_user_id", "session_handoffs",
                    ["user_id"])
    op.create_index("ix_session_handoffs_code_hash", "session_handoffs",
                    ["code_hash"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("device_id", sa.UUID(), nullable=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("ref_type", sa.String(32), nullable=True),
        sa.Column("ref_id", sa.UUID(), nullable=True),
        sa.Column("dedupe_key", sa.String(160), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"],
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "dedupe_key",
                            name="uq_notification_user_dedupe"),
    )
    op.create_index("ix_notifications_user_read_created", "notifications",
                    ["user_id", "read_at", "created_at"])

    op.create_table(
        "execution_jobs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("device_id", sa.UUID(), nullable=True),
        sa.Column("target", sa.String(16), nullable=False,
                  server_default="server"),
        sa.Column("tool", sa.String(128), nullable=False),
        sa.Column("arguments", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("risk_level", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(24), nullable=False,
                  server_default="queued"),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("approval_id", sa.UUID(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False,
                  server_default="3"),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"],
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "idempotency_key",
                            name="uq_execution_job_user_idem"),
    )
    op.create_index("ix_execution_jobs_user_status", "execution_jobs",
                    ["user_id", "status"])
    op.create_index("ix_execution_jobs_device_status", "execution_jobs",
                    ["device_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_execution_jobs_device_status", table_name="execution_jobs")
    op.drop_index("ix_execution_jobs_user_status", table_name="execution_jobs")
    op.drop_table("execution_jobs")
    op.drop_index("ix_notifications_user_read_created", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_session_handoffs_code_hash", table_name="session_handoffs")
    op.drop_index("ix_session_handoffs_user_id", table_name="session_handoffs")
    op.drop_table("session_handoffs")
    op.drop_index("ix_device_commands_user_id", table_name="device_commands")
    op.drop_index("ix_device_commands_device_status", table_name="device_commands")
    op.drop_table("device_commands")
    op.drop_index("ix_code_attempts_ip_hash", table_name="code_attempts")
    op.drop_index("ix_code_attempts_kind_ip_created", table_name="code_attempts")
    op.drop_table("code_attempts")
    op.drop_index("ix_pairing_codes_code_hash", table_name="pairing_codes")
    op.drop_index("ix_pairing_codes_user_id", table_name="pairing_codes")
    op.drop_table("pairing_codes")
    op.drop_index("ix_devices_credential_hash", table_name="devices")
    op.drop_index("ix_devices_fingerprint_hash", table_name="devices")
    with op.batch_alter_table("devices") as batch:
        for col in ("battery_percent", "app_version", "revoked_at",
                    "paired_at", "credential_expires_at", "credential_hash",
                    "permissions", "trust_level", "fingerprint_hash"):
            batch.drop_column(col)
