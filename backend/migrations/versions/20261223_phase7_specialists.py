"""Phase 7 specialists/MCP/A2A/Sentinel-full/Simulation/proactive.

Revision ID: 20261223_phase7_specialists
Revises: 20261223_phase6_devices
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261223_phase7_specialists"
down_revision: Union[str, Sequence[str], None] = "20261223_phase6_devices"
branch_labels = None
depends_on = None


def _table(name, columns, fks, uniques=()):
    op.create_table(
        name, *columns,
        *[sa.ForeignKeyConstraint([c], [ref], ondelete=od) for c, ref, od in fks],
        sa.PrimaryKeyConstraint("id"),
        *[sa.UniqueConstraint(*u[1:], name=u[0]) for u in uniques])


def upgrade() -> None:
    with op.batch_alter_table("sentinel_findings") as batch:
        batch.add_column(sa.Column("scan_profile", sa.String(32), nullable=True))
        batch.add_column(sa.Column("triage_note", sa.Text(), nullable=True))
        batch.add_column(sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))

    now = sa.func.now()
    _table("specialist_configs", [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("agent_key", sa.String(64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("budget_steps", sa.Integer(), nullable=True),
        sa.Column("model_policy", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False)],
        [("user_id", "users.id", "CASCADE")],
        [("uq_specialist_config_user_key", "user_id", "agent_key")])
    op.create_index("ix_specialist_configs_user_id", "specialist_configs", ["user_id"])

    _table("agent_runs", [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=True),
        sa.Column("agent_key", sa.String(64), nullable=False),
        sa.Column("role", sa.String(16), nullable=False, server_default="executor"),
        sa.Column("status", sa.String(24), nullable=False, server_default="assigned"),
        sa.Column("steps_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("budget_steps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("elapsed_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True)],
        [("user_id", "users.id", "CASCADE"), ("task_id", "agent_tasks.id", "SET NULL")])
    op.create_index("ix_agent_runs_user_created", "agent_runs", ["user_id", "created_at"])

    _table("delegation_records", [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=True),
        sa.Column("chain_id", sa.UUID(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("from_agent", sa.String(64), nullable=False),
        sa.Column("to_agent", sa.String(64), nullable=False),
        sa.Column("step_number", sa.Integer(), nullable=True),
        sa.Column("target", sa.String(512), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="handed_off"),
        sa.Column("conflict", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("handoff", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False)],
        [("user_id", "users.id", "CASCADE"), ("task_id", "agent_tasks.id", "SET NULL")])
    op.create_index("ix_delegation_records_user_chain", "delegation_records", ["user_id", "chain_id"])
    op.create_index("ix_delegation_records_chain_id", "delegation_records", ["chain_id"])

    _table("mcp_servers", [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("url", sa.String(512), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("status", sa.String(24), nullable=False, server_default="unknown"),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False)],
        [("user_id", "users.id", "CASCADE")],
        [("uq_mcp_server_user_url", "user_id", "url")])
    op.create_index("ix_mcp_servers_user_id", "mcp_servers", ["user_id"])

    _table("a2a_delegation_requests", [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("from_agent", sa.String(128), nullable=False),
        sa.Column("capability", sa.String(64), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending_approval"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True)],
        [("user_id", "users.id", "CASCADE")])
    op.create_index("ix_a2a_requests_user_status", "a2a_delegation_requests", ["user_id", "status"])

    _table("simulation_runs", [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="completed"),
        sa.Column("changes", sa.JSON(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False)],
        [("user_id", "users.id", "CASCADE"), ("project_id", "projects.id", "CASCADE")])
    op.create_index("ix_simulation_runs_user_project", "simulation_runs", ["user_id", "project_id"])

    _table("proactive_check_configs", [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(48), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("threshold_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("last_evaluated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False)],
        [("user_id", "users.id", "CASCADE")],
        [("uq_proactive_config_user_kind", "user_id", "kind")])
    op.create_index("ix_proactive_configs_user_id", "proactive_check_configs", ["user_id"])


def downgrade() -> None:
    for name in ("proactive_check_configs", "simulation_runs",
                 "a2a_delegation_requests", "mcp_servers",
                 "delegation_records", "agent_runs", "specialist_configs"):
        op.drop_table(name)
    with op.batch_alter_table("sentinel_findings") as batch:
        for col in ("verified_at", "resolved_at", "last_seen_at",
                    "first_seen_at", "triage_note", "scan_profile"):
            batch.drop_column(col)
