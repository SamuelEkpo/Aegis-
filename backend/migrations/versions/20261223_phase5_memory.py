"""Phase 5 memory: extend memories, graph, outcome ledger, tombstones.

Revision ID: 20261223_phase5_memory
Revises: 20261223_phase4_engineering

The embedding column stays JSON/NULL: Phase 5 retrieval is lexical BM25
+ graph; pgvector is Planned for PostgreSQL, not faked here.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261223_phase5_memory"
down_revision: Union[str, Sequence[str], None] = "20261223_phase4_engineering"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("memories") as batch:
        batch.add_column(sa.Column("kind", sa.String(32), nullable=False,
                                   server_default="conversation"))
        batch.add_column(sa.Column("project_id", sa.UUID(), nullable=True))
        batch.add_column(sa.Column("title", sa.String(255), nullable=True))
        batch.add_column(sa.Column("tags", sa.JSON(), nullable=False,
                                   server_default="[]"))
        batch.add_column(sa.Column("source", sa.String(128), nullable=False,
                                   server_default="user"))
        batch.add_column(sa.Column("created_by", sa.String(16),
                                   nullable=False, server_default="user"))
        batch.add_column(sa.Column("confidence", sa.Float(), nullable=False,
                                   server_default="1.0"))
        batch.add_column(sa.Column("status", sa.String(16), nullable=False,
                                   server_default="active"))
        batch.add_column(sa.Column("version", sa.Integer(), nullable=False,
                                   server_default="1"))
        batch.add_column(sa.Column("supersedes_id", sa.UUID(), nullable=True))
        batch.add_column(sa.Column("superseded_by_id", sa.UUID(),
                                   nullable=True))
        batch.add_column(sa.Column("invalidated_at",
                                   sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key("fk_memories_project_id", "projects",
                                 ["project_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_memories_user_status", "memories",
                    ["user_id", "status"])

    op.create_table(
        "memory_tombstones",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("memory_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"],
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_memory_tombstones_user_deleted",
                    "memory_tombstones", ["user_id", "deleted_at"])

    op.create_table(
        "graph_entities",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=True),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("name", sa.String(512), nullable=False),
        sa.Column("attributes", sa.JSON(), nullable=True),
        sa.Column("source", sa.String(128), nullable=False,
                  server_default="user"),
        sa.Column("confidence", sa.Float(), nullable=False,
                  server_default="1.0"),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"],
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"],
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "project_id", "entity_type", "name",
                            name="uq_graph_entity_owner_project_type_name"),
    )
    op.create_index("ix_graph_entities_user_id", "graph_entities",
                    ["user_id"])

    op.create_table(
        "graph_relations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=True),
        sa.Column("source_entity_id", sa.UUID(), nullable=False),
        sa.Column("target_entity_id", sa.UUID(), nullable=False),
        sa.Column("relation_type", sa.String(64), nullable=False),
        sa.Column("source", sa.String(128), nullable=False,
                  server_default="user"),
        sa.Column("confidence", sa.Float(), nullable=False,
                  server_default="1.0"),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"],
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"],
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_entity_id"], ["graph_entities.id"],
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_entity_id"], ["graph_entities.id"],
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "source_entity_id",
                            "target_entity_id", "relation_type",
                            name="uq_graph_relation_owner_edge"),
    )
    op.create_index("ix_graph_relations_user_id", "graph_relations",
                    ["user_id"])
    op.create_index("ix_graph_relations_source", "graph_relations",
                    ["source_entity_id"])
    op.create_index("ix_graph_relations_target", "graph_relations",
                    ["target_entity_id"])

    op.create_table(
        "outcome_ledger",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=True),
        sa.Column("project_id", sa.UUID(), nullable=True),
        sa.Column("tool", sa.String(128), nullable=True),
        sa.Column("approach", sa.String(255), nullable=True),
        sa.Column("verdict", sa.String(16), nullable=False),
        sa.Column("evidence_hash", sa.String(64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"],
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["agent_tasks.id"],
                                ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"],
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_outcome_ledger_user_created", "outcome_ledger",
                    ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_outcome_ledger_user_created",
                  table_name="outcome_ledger")
    op.drop_table("outcome_ledger")
    op.drop_index("ix_graph_relations_target", table_name="graph_relations")
    op.drop_index("ix_graph_relations_source", table_name="graph_relations")
    op.drop_index("ix_graph_relations_user_id", table_name="graph_relations")
    op.drop_table("graph_relations")
    op.drop_index("ix_graph_entities_user_id", table_name="graph_entities")
    op.drop_table("graph_entities")
    op.drop_index("ix_memory_tombstones_user_deleted",
                  table_name="memory_tombstones")
    op.drop_table("memory_tombstones")
    op.drop_index("ix_memories_user_status", table_name="memories")
    with op.batch_alter_table("memories") as batch:
        batch.drop_constraint("fk_memories_project_id", type_="foreignkey")
        for col in ("invalidated_at", "superseded_by_id", "supersedes_id",
                    "version", "status", "confidence", "created_by",
                    "source", "tags", "title", "project_id", "kind"):
            batch.drop_column(col)
