# 13 — Advanced Modules (Digital Twin, Sentinel, Engineering Intelligence)

Status: **Planned** (Samuel, 23 Dec 2026: integrate the advanced proposal). Nothing in this
document is implemented at `8291c2b`; do not claim otherwise. This is a specification
integration into the existing Phase 0–8 roadmap (`12_ROADMAP.md`), not a parallel roadmap
and not permission to build everything at once.

## Client rule: web + phone, no Windows native client
Samuel has no laptop; the Windows/desktop stage stays removed. The proposal's "Desktop
Command Centre" is therefore integrated as a **Web Command Centre**: the same React/PWA
workspace in a responsive large-screen layout when opened in any browser (project
management, task/agent control, code review, approvals, audit). It is not a Windows/Tauri
application and creates no Windows build, signing, or support commitment. The **Mobile
Control Centre** is the PWA/Android client on the Galaxy A32 (monitor, approve, alerts,
voice task creation). Session handoff is web ↔ phone. IDE intelligence, if built, is an
API/MCP surface a future IDE can call — not a desktop client stage — and stays deferred
until Samuel restores a laptop/desktop stage or approves a remote-IDE (e.g. Codespaces)
target. Remote execution runs in isolated cloud sandboxes/worktrees, never unrestricted
on Samuel's phone; the A32 remains a lightweight client, not a model/execution host.

## Architectural rule: modules, not one enormous agent
AEGIS Core owns orchestration, identity, policy, approvals, budgets, execution,
verification, and audit. Each advanced capability is an independent module behind a
typed interface, with its own permission scope, risk levels (see
`07_SECURITY_AND_GOVERNANCE.md`), budget, and evaluation suite. A module may propose;
only Core policy + approval + executor may act. No module grants itself permissions,
reads credentials, or mutates policy/prompts/memory silently.

## 1. Intelligence upgrades
- **Context Intelligence Engine** (Phase 4, on Phase 5 memory): project context pack per
  task — architecture, dependencies, conventions, prior changes/decisions, known bugs —
  assembled with provenance and a token budget; stale context is labelled, not hidden.
- **Multi-Path Reasoning** (Phase 3): for complex tasks, generate ≥2 candidate approaches
  with trade-offs, cost/risk estimates, and a selected strategy recorded in the task
  graph. Bounded by budget; trivial tasks skip it. Reasoning traces shown to users are
  summaries/evidence, not claimed chain-of-thought.
- **Knowledge Graph Memory** (Phase 5): typed nodes/edges for files, symbols, services,
  dependencies, decisions, incidents; every edge carries provenance/confidence; user can
  inspect/correct/delete. Untrusted content never becomes graph fact/instruction silently
  (memory-poisoning defence). Storage: PostgreSQL + pgvector first; a graph DB only if a
  measured query need proves it.
- **Model Intelligence Benchmarking** (Phase 2 harness, ongoing): golden-task evals per
  provider/model for coding accuracy, reasoning, latency, reliability, cost. Routing uses
  measured results on AEGIS tasks, not popularity. No benchmark claim without a dated,
  reproducible run; free-tier quotas are recorded as constraints, not hidden.

## 2. Advanced engineering capabilities (Phase 4 unless stated)
Codebase X-Ray (repo/architecture map + weaknesses) · Predictive Bug Detection (risk
patterns flagged as hypotheses with evidence, never presented as proven defects) ·
Automated Refactoring Intelligence (duplication/complexity findings; edits only in an
isolated worktree with tests + approval) · Dependency Intelligence (outdated/vulnerable/
incompatible deps, upgrade impact) · API Intelligence (contracts, auth, breaking-change
detection) · Database Intelligence (schema/migrations/query plans; read-only analysis by
default, no prod writes) · Performance Profiler (Phase 7; CPU/memory/DB/network
bottlenecks from real traces, not guesses) · Regression Intelligence (affected-feature
prediction driving test selection) · Documentation Synchronizer (doc diffs proposed with
code diffs, reviewed together) · Release Intelligence (release notes, readiness checks,
deployment-risk/rollback plan; deployment itself still needs Samuel's approval).

## 3. AEGIS Sentinel — security subsystem (basics Phase 4, full Phase 7/8)
SAST · SCA/dependency vulnerabilities · secret/credential detection · API security and
authn/authz review · container/infrastructure scanning · threat modelling · security
regression tests · DAST **only against explicitly authorised targets** (Samuel's own
staging/test environments, recorded authorisation, rate limits, stop control) · remediation
proposals verified by re-scan + tests. Sentinel dashboard (web + phone): findings by
severity, affected component, remediation status, audit history. Hard boundary: analysing
Samuel's own project ≠ testing external systems; no unauthorised scanning, exploitation,
or credential use, ever. Findings are labelled confirmed / likely / informational with
evidence; a scanner hit is not proof of exploitability.

## 4. Autonomous engineering pipeline (Phase 3 runtime, Phase 4 engineering)
Understand → plan (task graph + acceptance criteria) → implement in isolated
worktree/sandbox → test (unit/integration/security/browser as applicable) → independent
verification against artifacts → approval → commit/PR preparation. No merge/deploy
without Samuel. Extensions: **Self-Healing Development** (bounded diagnosis + correction
attempts with attempt/time/cost caps, then escalate — never an unbounded retry loop) ·
**Checkpoint Recovery** (workspace/task snapshots, restore to known-good) · **Parallel
Task Execution** (independent steps only, per-task budgets, conflict detection on shared
files) · **Implementation Comparison** (multi-path candidates compared on tests/cost/
risk before selection) · **Change Impact Simulator** (Digital Twin query before editing)
· **Continuous Verification** (checks at each step, not only at the end).

## 5. Device & workspace intelligence (Phase 6)
Web Command Centre (above) · Mobile Control Centre · trusted-device pairing/revocation ·
live workspace sync · remote task monitoring · cross-device notifications · voice task
creation (manual activation first) · screen/visual debugging only with explicit consent,
per-session, with visible indicator and redaction · web ↔ phone session handoff.
Android background limits respected: foreground-service notifications, WorkManager for
deferrable work, battery-measured wake word only as an experiment.

## 6. Premium modules
- **Project Digital Twin** (v1 Phase 4, simulation Phase 7): continuously updated model
  of architecture, components, dependencies, data flows, and known risks, fed by X-Ray +
  Knowledge Graph + change history. Used to simulate change impact before touching code.
  Twin predictions are estimates with confidence, verified against real diffs/tests after.
- **AI Engineering Team** (Phase 7, after core runtime): specialist agents — architecture,
  backend, frontend, database, security (Sentinel), QA, DevOps, documentation — coordinated
  by Core, each least-privilege, independently evaluated. No specialist-to-specialist
  trust by default; handoffs are typed, audited, and policy-checked.
- **Engineering Simulation Lab** (Phase 7): isolated experiments for architecture,
  configuration, dependency, and performance scenarios; results recorded as evidence,
  never auto-promoted to production.
- **Engineering Learning Intelligence** (Phase 5 records, Phase 7 use): learns only from
  **verified** outcomes, failed tests, and Samuel's corrections — outcome ledger with
  provenance. It may propose planning/routing improvements; it must not silently retrain
  models, rewrite prompts/policy, or treat its own generated output as ground truth.
  Changes ship only after evaluation + Samuel's approval.

## 7. Governance & reliability (foundational, Phase 1–3, not optional)
Action-bound approvals · tamper-evident audit · per-agent permission isolation · execution
budgets (model spend, runtime, tool calls) · emergency stop · workspace snapshots ·
credential vault (keys never in model context) · model failover without task-state loss ·
agent evaluation · supply-chain verification of tools/packages/integrations before use.
See `07_SECURITY_AND_GOVERNANCE.md` and `11_TESTING_AND_EVALUATION.md`.

## Phase mapping (summary)
Phase 1 secure core/governance → 2 gateway + benchmarking harness → 3 runtime
(multi-path, parallel, checkpoints, self-healing, continuous verification) → 4 engineering
(Context Engine, X-Ray, Digital Twin v1, dependency/API/DB/regression/docs/release,
Sentinel basics) → 5 memory/knowledge graph + outcome ledger → 6 web/phone command
centres, pairing, handoff, remote execution → 7 Engineering Team, Sentinel full,
Simulation Lab, profiler, MCP/IDE surface, proactive monitoring → 8 production readiness
(adversarial/security assessment, backup drills, A32 proof).
Deferred: Windows/native desktop, foundation-model training, always-on voice,
unrestricted shell, autonomous production deploys, public marketplace, A2A federation
before the internal runtime is reliable, DAST against anything not explicitly authorised.

## Acceptance rule for every module
Before a module is called Available: typed interface + permission scope documented,
golden-task evals passing with exact counts, failure/budget behaviour tested, audit
evidence visible in web/phone UI, and Samuel's phase approval. Until then: Planned or
In development, labelled honestly.
