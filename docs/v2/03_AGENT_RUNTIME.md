# 03 — Agent Runtime
Task graph: decompose → dependencies → parallel/sequential steps → durable checkpoints →
pause/resume → failure recovery → budgets/cancellation → evidence-based completion.
States: queued/planning/awaiting_approval/running/verifying/completed/failed/cancelled.
Every step: idempotency key, timeout, retry policy, tool allowlist, risk level, audit event.
Independent verifier checks acceptance criteria against real artifacts — never the agent's summary.
Specialists (Phase 7, after core): research, engineering, security, debugging, QA, docs, DevOps, verifier.
Runtime extensions (Planned): Multi-Path Reasoning + Implementation Comparison, parallel
independent steps, checkpoint recovery, bounded self-healing (attempt/time/cost caps then
escalate), continuous verification, Change Impact Simulator queries. See `13_ADVANCED_MODULES.md`.
