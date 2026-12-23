# 09 — API & Database Contracts
REST + SSE/WebSocket streaming. Versioned `/api/v1`; typed schemas; no silent contract changes.
Core tables: users, devices, sessions (per-device), conversations, messages, tasks, task_steps,
approvals, audit_events, memories, projects, provider_usage. Migrations for every schema change;
prod runs `alembic upgrade head`; health = real DB check. Idempotency keys on mutating task/tool calls.
Advanced-module tables (when built, via migrations): knowledge_nodes/edges, twin_snapshots,
sentinel_findings, model_benchmarks, outcome_ledger, simulation_runs, checkpoints.
Module APIs are typed/versioned; mutating calls keep idempotency + audit requirements.
