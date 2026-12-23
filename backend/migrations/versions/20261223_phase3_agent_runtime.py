"""Phase 3 agent runtime: durable task graph, checkpoints, approval output.

Revision ID: 20261223_phase3_runtime
Revises: 20261223_phase2_gateway
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261223_phase3_runtime"
down_revision: Union[str, Sequence[str], None] = "20261223_phase2_gateway"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for col, typ in [("plan", sa.JSON()), ("acceptance_criteria", sa.JSON()),
                     ("checkpoint", sa.JSON()), ("result", sa.JSON()),
                     ("error", sa.Text()),
                     ("max_steps", sa.Integer()),
                     ("deadline_seconds", sa.Integer())]:
        op.add_column("agent_tasks", sa.Column(col, typ, nullable=True))
    op.execute("UPDATE agent_tasks SET max_steps=20 WHERE max_steps IS NULL")
    op.execute("UPDATE agent_tasks SET deadline_seconds=300 WHERE deadline_seconds IS NULL")
    for col, typ in [("depends_on", sa.JSON()), ("attempts", sa.Integer()),
                     ("max_attempts", sa.Integer()),
                     ("idempotency_key", sa.String(128)),
                     ("approval_id", sa.UUID()), ("error", sa.Text()),
                     ("started_at", sa.DateTime(timezone=True))]:
        op.add_column("task_steps", sa.Column(col, typ, nullable=True))
    op.execute("UPDATE task_steps SET attempts=0 WHERE attempts IS NULL")
    op.execute("UPDATE task_steps SET max_attempts=2 WHERE max_attempts IS NULL")
    op.create_index("uq_task_steps_idempotency", "task_steps",
                    ["idempotency_key"], unique=True)
    op.add_column("approval_requests", sa.Column("result", sa.JSON(), nullable=True))
    op.add_column("approval_requests", sa.Column("task_step_id", sa.UUID(), nullable=True))


def downgrade() -> None:
    op.drop_column("approval_requests", "task_step_id")
    op.drop_column("approval_requests", "result")
    op.drop_index("uq_task_steps_idempotency", table_name="task_steps")
    for col in ["started_at", "error", "approval_id", "idempotency_key",
                "max_attempts", "attempts", "depends_on"]:
        op.drop_column("task_steps", col)
    for col in ["deadline_seconds", "max_steps", "error", "result",
                "checkpoint", "acceptance_criteria", "plan"]:
        op.drop_column("agent_tasks", col)
