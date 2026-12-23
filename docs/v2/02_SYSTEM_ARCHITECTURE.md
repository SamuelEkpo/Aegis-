# 02 — System Architecture
Clients (PWA, Android, voice) → API gateway/identity → Core orchestrator → {model router, planner,
memory, evaluator} → durable task engine → specialist agents → workers → policy/approval → MCP /
device agents / sandboxes / external APIs → verifier → audit/evidence. Data: PostgreSQL+pgvector,
Redis, artifact storage; SQLite local/dev only. Modular monolith first; no premature microservices.
Orchestration: LangGraph (benchmark OpenAI Agents SDK in Phase 3 spike; one runtime only).
MCP = integration standard; A2A later. OpenTelemetry tracing (agents/tools/memory/MCP).
Principle: agents propose; policy+execution layers decide.
Advanced modules plug into Core as independent typed-interface services (Context Engine,
Digital Twin, Sentinel, Simulation Lab, specialists); Core retains orchestration, policy,
approvals, budgets, execution, verification, audit. See `13_ADVANCED_MODULES.md`.
Web Command Centre = responsive large-screen PWA layout; no Windows/Tauri client.
