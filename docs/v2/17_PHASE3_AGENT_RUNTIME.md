# 17 — Phase 2 audit + Phase 3 agent runtime (23 Dec 2026, `aegis-v2`)

Samuel: "Audit phase 2 and proceed to phase 3." Web/phone only; `main` untouched.

## Phase 2 audit (baseline reproduced 60 passed/1 skipped, then fixed)
1. NVIDIA streaming dropped tool-call deltas — now accumulated by index,
   parsed at finish; malformed arguments raise instead of silently `{}`.
2. Malformed tool arguments (both providers) were silently emptied — a
   mutated proposal could execute with wrong args. Now ProviderError.
3. Malformed SSE chunks were skipped, saving incomplete replies as
   complete. Now ProviderError (mid-stream failure stores user msg only).
4. Circuit breaker was bypassed by default/preferred provider on every
   request. Now open circuit skips all; probe after cooldown.
5. Preferred provider ignored capability/context requirements. Explicit
   preference that cannot meet them errors honestly; default is filtered.
6. Context budget was not a hard cap (system/final message could exceed).
   Now trimmed visibly to budget. Arbitrary message roles rejected.
7. Duplicate tool names / non-object tool schemas rejected; health state
   lock-guarded. Empty stream chunks no longer count as produced output.
Each fix has a regression test in `tests/test_phase3_runtime.py`.

## Phase 3 implemented
- Durable task graph: structured plan (allowlisted tools only, deps must
  reference earlier steps, max-steps budget), multi-path alternatives +
  selected approach recorded, acceptance criteria.
- Runtime (`core/agent_runtime.py`): dependency-ordered sequential
  execution, policy decision per step, approval pause (action-bound
  Phase 1 records; approval output captured so resume never re-executes),
  bounded retries (max_attempts ≤5), deadline budget, checkpoint after
  every step (completed steps + outputs hash), crash recovery of stale
  `running` steps, emergency-stop honouring, audit events, idempotent
  re-run (completed steps/terminal tasks never re-executed).
- Independent verifier: criteria checked against actual step outputs
  (`all_steps_completed`, `step_completed`, `output_contains`); task
  completes only if verified, evidence stored in `result`.
- API: create with steps, run, pause, resume, cancel; owner-scoped.
  PWA Tasks tab creates a real planned task and Run/resume.
- Migration `20261223_phase3_runtime` (SQLite-safe unique index).

## Evidence
Backend **71 passed, 1 skipped** (11 new tests). Frontend tests/typecheck/
build recorded in the delivery report.

## Honest limits
Sequential in-process execution — no parallel workers, LangGraph spike not
done, no specialist agents, no model-generated plans yet (structured plans
only; gateway tool-call proposals can feed this next), Postgres migration
unexercised, CI workflow still needs Samuel's push, live provider reply
still pending Railway key re-paste, no deploy/A32 test — branch only.
