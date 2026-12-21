# Database Schema

**Status:** Draft (Milestone 0)

## Purpose

Initial entities; SQLite locally, PostgreSQL + pgvector in cloud, schema portable between them.

## Entities (initial)

- `users`: id UUID PK, email unique, password_hash, display_name, is_active, created_at, updated_at
- `devices`: id UUID PK, user_id FK, device_name, device_type, platform, platform_version, device_status, last_seen_at, created_at
- `conversations`: id UUID PK, user_id FK, title, created_at, updated_at
- `messages`: id UUID PK, conversation_id FK, role, content, provider nullable, model nullable, created_at
- `memories`: id UUID PK, user_id FK, memory_type, content, embedding nullable (pgvector in cloud), importance, created_at, updated_at, expires_at nullable
- `agent_tasks`: id UUID PK, user_id FK, device_id nullable FK, title, description, status, risk_level, created_at, started_at, completed_at
- `task_steps`: id UUID PK, task_id FK, step_number, tool_name nullable, input_data JSON, output_data JSON nullable, status, created_at, completed_at
- `audit_events`: id UUID PK, user_id/device_id/task_id nullable FKs, event_type, action, result, metadata JSON, created_at

Later: device sessions, tool definitions/permissions, model providers/usage, approvals, refresh-token records.

## Requirements

UUID primary keys, foreign-key integrity, indexed user/task references, UTC timestamps, Alembic migrations, explicit memory retention, encryption for sensitive stored information, audit records protected from ordinary modification. API secrets never stored in the database; use environment/secrets manager.

## OPEN DECISION

- Embedding model/dimension for pgvector when memory milestone (0.6) arrives.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
