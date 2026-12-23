# 02 — System Architecture
Clients (PWA, Android, voice) → API gateway/identity → Core orchestrator → {model router, planner,
memory, evaluator} → durable task engine → specialist agents → workers → policy/approval → MCP /
device agents / sandboxes / external APIs → verifier → audit/evidence. Data: PostgreSQL+pgvector,
Redis, artifact storage; SQLite local/dev only. Modular monolith first; no premature microservices.
Orchestration: LangGraph (benchmark OpenAI Agents SDK in Phase 3 spike; one runtime only).
MCP = integration standard; A2A later. OpenTelemetry tracing (agents/tools/memory/MCP).
Principle: agents propose; policy+execution layers decide.
