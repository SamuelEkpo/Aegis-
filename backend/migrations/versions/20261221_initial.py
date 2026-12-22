"""initial schema

Revision ID: 20261221_initial
Create Date: 2026-12-21 17:20:00.000000

"""
from alembic import op
import sqlalchemy as sa
import uuid
from sqlalchemy import UUID

# revision identifiers, used by Alembic.
revision = "20261221_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            email VARCHAR(255) UNIQUE NOT NULL,
            password_hash VARCHAR(128) NOT NULL,
            display_name VARCHAR(128),
            is_active BOOLEAN DEFAULT TRUE NOT NULL,
            refresh_token_hash VARCHAR(128),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS ix_users_email ON users(email);

        CREATE TABLE IF NOT EXISTS devices (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            device_name VARCHAR(128) NOT NULL,
            device_type VARCHAR(64) NOT NULL,
            platform VARCHAR(64) NOT NULL,
            platform_version VARCHAR(32),
            device_status VARCHAR(32) DEFAULT 'online' NOT NULL,
            last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS ix_devices_user_id ON devices(user_id);
        CREATE INDEX IF NOT EXISTS ix_devices_last_seen ON devices(last_seen_at);

        CREATE TABLE IF NOT EXISTS conversations (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title VARCHAR(255),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS ix_conversations_user_id ON conversations(user_id);

        CREATE TABLE IF NOT EXISTS messages (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            role VARCHAR(32) NOT NULL,
            content TEXT NOT NULL,
            provider VARCHAR(64),
            model VARCHAR(128),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS ix_messages_conversation_id ON messages(conversation_id);
        CREATE INDEX IF NOT EXISTS ix_messages_created_at ON messages(created_at);

        CREATE TABLE IF NOT EXISTS memories (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            memory_type VARCHAR(32) NOT NULL,
            content TEXT NOT NULL,
            importance INTEGER DEFAULT 1 NOT NULL,
            embedding JSON,
            expires_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS ix_memories_user_id ON memories(user_id);
        CREATE INDEX IF NOT EXISTS ix_memories_importance ON memories(importance);

        CREATE TABLE IF NOT EXISTS agent_tasks (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            device_id UUID REFERENCES devices(id) ON DELETE SET NULL,
            title VARCHAR(255) NOT NULL,
            description TEXT,
            status VARCHAR(32) DEFAULT 'pending' NOT NULL,
            risk_level INTEGER DEFAULT 0 NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            started_at TIMESTAMPTZ,
            completed_at TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS ix_agent_tasks_user_id ON agent_tasks(user_id);
        CREATE INDEX IF NOT EXISTS ix_agent_tasks_status ON agent_tasks(status);

        CREATE TABLE IF NOT EXISTS task_steps (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            task_id UUID NOT NULL REFERENCES agent_tasks(id) ON DELETE CASCADE,
            step_number INTEGER NOT NULL,
            tool_name VARCHAR(128),
            input_data JSON,
            output_data JSON,
            status VARCHAR(32) DEFAULT 'pending' NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            completed_at TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS ix_task_steps_task_id ON task_steps(task_id);
        CREATE INDEX IF NOT EXISTS ix_task_steps_step_number ON task_steps(step_number);

        CREATE TABLE IF NOT EXISTS audit_events (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID REFERENCES users(id) ON DELETE SET NULL,
            device_id UUID REFERENCES devices(id) ON DELETE SET NULL,
            task_id UUID REFERENCES agent_tasks(id) ON DELETE SET NULL,
            event_type VARCHAR(64) NOT NULL,
            action TEXT NOT NULL,
            result VARCHAR(32) NOT NULL,
            metadata JSON,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS ix_audit_events_user_id ON audit_events(user_id);
        CREATE INDEX IF NOT EXISTS ix_audit_events_created_at ON audit_events(created_at);
    """)


def downgrade() -> None:
    op.execute("""
        DROP INDEX IF EXISTS ix_audit_events_created_at;
        DROP INDEX IF EXISTS ix_audit_events_user_id;
        DROP TABLE IF EXISTS audit_events;

        DROP INDEX IF EXISTS ix_task_steps_step_number;
        DROP INDEX IF EXISTS ix_task_steps_task_id;
        DROP TABLE IF EXISTS task_steps;

        DROP INDEX IF EXISTS ix_agent_tasks_status;
        DROP INDEX IF EXISTS ix_agent_tasks_user_id;
        DROP TABLE IF EXISTS agent_tasks;

        DROP INDEX IF EXISTS ix_memories_importance;
        DROP INDEX IF EXISTS ix_memories_user_id;
        DROP TABLE IF EXISTS memories;

        DROP INDEX IF EXISTS ix_messages_created_at;
        DROP INDEX IF EXISTS ix_messages_conversation_id;
        DROP TABLE IF EXISTS messages;

        DROP INDEX IF EXISTS ix_conversations_user_id;
        DROP TABLE IF EXISTS conversations;

        DROP INDEX IF EXISTS ix_devices_last_seen;
        DROP INDEX IF EXISTS ix_devices_user_id;
        DROP TABLE IF EXISTS devices;

        DROP INDEX IF EXISTS ix_users_email;
        DROP TABLE IF EXISTS users;
    """)