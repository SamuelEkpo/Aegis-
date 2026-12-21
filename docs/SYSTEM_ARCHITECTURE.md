# System Architecture

**Status:** Draft (Milestone 0)

## Purpose

High-level architecture: intelligence core, model gateway, agent runtime, security gateway, device agents.

## Logical architecture

```text
User (voice/text) → Intelligence Core (intent, context, planning)
  → Model Gateway (NVIDIA NIM, Gemini; later OpenAI/Anthropic/Grok)
  → Agent Runtime (planner, tool router, executor, verifier, scheduler)
  → Security Gateway (identity, permissions, policy, audit)
  → Device Integration Layer (tool registry, device comms, sync)
  → Android Agent | Windows Agent
Memory services (working, episodic, semantic, procedural, device, project)
sit beside the core with user-controlled retention.
```

## Backend service boundaries (modular monolith first)

API gateway, authentication, intelligence core, model gateway, agent runtime, memory service, device registry, tool registry, policy engine, task service, audit service, notification service — implemented as modules, split into microservices only if scaling/operations justify it.

## Technology baseline

Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, Alembic, HTTPX, pytest; SQLite locally (Sprint 01), PostgreSQL + pgvector in cloud; Redis coordination/worker where supported; Docker Compose where supported; Kotlin/Jetpack Compose Android; Tauri/React Windows + local Python agent; WebSockets for live task/device events.

## Key flows

Command → intent/context retrieval → plan → policy evaluation → approval if required → model/tool selection → execute → verify → recover/re-plan on failure → persist result → notify user.

## OPEN DECISION

- Cloud host for backend when it leaves local development (cost, region, backups).
- Whether intelligence core ever runs fully on-device beyond the offline intent tier.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
