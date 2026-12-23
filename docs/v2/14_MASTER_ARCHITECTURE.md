# 14 — Master Architecture and Feature Expansion Specification

Product: AEGIS AI Engineering Operating System. Version 2.0. Status: proposed
engineering baseline, integrated 23 Dec 2026. Implementation assistant: Claude Code.
Architecture/independent review: ChatGPT (as supplied). Owner/final authority: Samuel.

> **Binding adaptation (Samuel, 21 + 23 Dec 2026): web/phone only.** Every
> Windows/desktop/Tauri reference in the supplied master spec is **deferred/excluded**
> until Samuel explicitly restores that stage (he has no laptop). "Desktop Command
> Centre" = Web Command Centre: responsive large-screen PWA in any browser.
> VS Code/JetBrains are deferred API/MCP surfaces, not built clients.
> Where this document conflicts with `00_PHASE0_AUDIT.md` on current state, the audit
> wins; where it conflicts with earlier v2 docs on scope, log it in `DECISIONS.md`.
> All capabilities below are **Planned** unless the audit/README labels them Available.

## 1. Vision and principles
Understand, analyse, plan, build, test, secure and maintain software projects; beyond a
coding assistant: AI intelligence, engineering tools, project context, autonomous
workflows, security operations and human approvals under one coordinated system.
Clients: web workspace (PWA), Android companion (Galaxy A32). Local (phone, lightweight)
+ cloud execution; multiple providers; specialist agents; external integrations.
Principles: controlled autonomy; human approval for consequential operations;
independent verification; isolated execution; provider independence; persistent,
traceable context; secure credentials/permissions; modular, testable, extensible.

## 2. Architecture layers
A Clients: web PWA, Android; future IDE integrations (deferred). No Windows.
B API & Identity: gateway, auth, sessions, devices, access control, rate limiting, validation.
C AEGIS Core: orchestration, agent coordination, policy, approvals, workflow state,
recovery, verification coordination, audit.
D Intelligence Engine: model registry, provider adapters, adaptive routing, context
intelligence, multi-path reasoning, memory retrieval, evaluation, cost/latency.
E Engineering Runtime: planner, workers, specialists, workspace/sandbox managers,
testing engine, checkpoints, recovery.
F Governance & Security: permissions, approvals, Sentinel scanning, credential vault,
risk classification, audit, emergency stop.
G Integration Platform: GitHub first; GitLab/Bitbucket, Docker, Kubernetes, Playwright,
GitHub Actions, Vercel, AWS, GCP, Linear, Jira, Slack, Discord, MCP tools (phased,
each needs Samuel's approval + scoped permissions).
H Data & Observability: PostgreSQL, pgvector, Redis, artifact storage, project
metadata, execution records, OpenTelemetry, dashboards.

## 3. Intelligence Engine
- **Context Intelligence:** repo structure, languages, frameworks, dependencies,
  architecture relationships, conventions, tests, configuration, decision history.
  Acceptance: structured project profile; per-task retrieval; source + freshness
  metadata; facts vs assumptions distinguished; repo changes invalidate stale context.
- **Multi-Path Reasoning:** alternatives, trade-offs, risk, complexity, dependencies,
  verification strategy. Expose concise decisions/evidence/assumptions — never hidden
  model reasoning.
- **Model Benchmarking/Routing:** OpenAI, Anthropic, Gemini, xAI Grok, NVIDIA NIM
  (adapters phased; NVIDIA+Gemini first, keys env/vault only). Capability registry,
  structured tool calls, streaming, fallback, health, usage/latency/cost, quality
  evaluation, user preferences. Routing by capability, measured quality, availability,
  privacy, cost. No provider receives data violating project privacy policy.
- **Knowledge Graph Memory:** projects/files/functions/classes/APIs/tables/dependencies/
  decisions/bugs/tasks/checkpoints; provenance, timestamps, confidence; correction,
  invalidation, deletion.

## 4. Engineering Intelligence modules (Planned, phased — see 13)
Codebase X-Ray (navigable architecture map, circular deps, tech debt, incremental
re-analysis, uncertainty reported); Predictive Bug Detection (risks, not confirmed
defects, until verified); Refactoring Intelligence (duplication/complexity/dead code,
proposals, safe execution, before/after, verification suite must pass); Dependency
Intelligence (inventory, vulnerabilities, compatibility, licences, lockfiles; no
auto install/upgrade without authorisation); API Intelligence (endpoint/OpenAPI,
validation, auth review, breaking changes, contract tests); Database Intelligence
(schema/migrations/queries/indexes/relationships/integrity; production mutations need
explicit approval); Performance Intelligence (CPU/memory/query/network/frontend,
regressions); Regression Intelligence (impact analysis, test selection/mapping,
record of tests run AND not run); Documentation Synchronizer (README/API/architecture/
changelog/ADRs, verified against implementation); Release Intelligence (notes,
readiness, deployment risk — no autonomous production deploy).

## 5. Autonomous Engineering Runtime
Lifecycle: receive → validate permissions → load context → analyse → plan → tools →
risk → approval → isolated workspace → execute → test → independent verification →
report → final approval where needed → commit/prepare delivery → audit.
Recovery: failure detection/classification, recovery planning, **bounded** retry,
workspace restoration, checkpoint comparison, reporting; never loop a failed operation.
Parallel execution: isolated workers, coordination, resource limits, conflict detection,
independent logs, reconciliation, final integration verification; no uncoordinated
shared-state writes. Checkpoints: snapshots, before/after, history, restore, diff;
never a substitute for version control. Bounded self-healing, implementation
comparison, change-impact simulation, continuous verification per `13_ADVANCED_MODULES.md`.

## 6. AEGIS Sentinel
SAST, DAST, SCA, secret detection, API security, authn/authz review, container and
infrastructure scanning, threat modelling, security regression, remediation
verification. Dashboard: counts, severity, components, source, remediation status,
risk history, test results, outstanding approvals. Boundaries: authorised targets
only; external testing needs explicit authorisation; credentials outside prompts;
scoped tool permissions; destructive actions need approval; findings keep evidence;
remediation independently verified.

## 7. Project Digital Twin
Continuously updated architecture representation: components, services, APIs, database
relationships, dependencies, infrastructure, data flows, security boundaries,
deployment relationships. Visualisation, change/dependency impact simulation, risk,
drift detection, before/after, improvement suggestions. v1 = static/dependency-aware;
advanced simulation only after the project graph is reliable.

## 8. AI Engineering Team
Architecture, Backend, Frontend, Database, Security, QA, DevOps, Documentation,
Performance agents. Each: responsibility, capabilities, permission scope, model policy,
budget, context, output contract, verification. Central orchestrator assigns/reconciles;
agents never self-grant permissions or bypass approvals.

## 9. Engineering Simulation Lab
Isolated architecture/dependency/configuration/performance/migration/build/deployment
experiments and comparative implementation analysis. Isolated from production, clearly
labelled simulation.

## 10. Cross-device (web/phone only)
Web Command Centre: project dashboard, agent workspace, tasks, architecture explorer,
security dashboard, execution monitoring, model configuration, approval centre —
responsive PWA, large-screen layout in any browser, web↔phone session handoff.
Android companion (A32): task monitoring, approvals, notifications, project status,
execution history, voice submission, device management; respect Android background/
battery limits; A32 is a lightweight client, never a large-model host.
Windows desktop: **deferred/excluded** (see header). IDE: VS Code first as deferred
API/MCP surface (context, task submission, diffs, approvals, monitoring, tests);
JetBrains after interfaces stabilise.

## 11. Voice and Visual Intelligence
Voice submission, STT/TTS, visual error analysis, screenshot interpretation, UI
debugging, browser-assisted verification, visual regression. Manual activation first;
always-on wake word is a measured experiment, not a claim. Same authorisation rules
as text.

## 12. Governance
Risk levels (classification, not permission grants): 0 read-only; 1 low-risk local;
2 reversible workspace; 3 dependency/config/external; 4 sensitive/infrastructure/
production-impacting; 5 destructive/highly privileged. Policy decides approval from
action, scope, environment, impact. Approvals: action- and parameter-bound,
target-bound, time-limited, single-use/non-replayable, audited, invalidated on change;
atomic transitions + idempotency under concurrency. Emergency Stop: block new
execution, signal workers, cancel cancellable work, preserve audit, report what could
not be interrupted; never claim an external operation was reversed when it was not.

## 13. Integration Platform
Initial: GitHub, Docker, Playwright, GitHub Actions (VS Code surface deferred).
Subsequent, each approved/scoped: GitLab, Bitbucket, JetBrains, Vercel, AWS, GCP,
Linear, Jira, Slack, Discord. MCP = controlled tool protocol (permission gateway
around every tool). A2A = future interoperability, not a prerequisite for the internal
runtime. Every integration: auth, permission scoping, discovery, input/output
validation, timeouts, logging, revocation, health monitoring.

## 14. Data architecture
PostgreSQL (persistent), pgvector (semantic), Redis (cache/coordination/transient),
artifact storage (logs/reports/files/snapshots). Domains: users, devices, sessions,
projects/profiles, tasks, agent runs/definitions, tool executions, approvals,
checkpoints, model configs, provider usage, memories, security findings, audit events,
integration connections. Credentials encrypted and isolated from ordinary data,
never in model context.

## 15. Observability and evaluation
OpenTelemetry-compatible. Track task completion/duration, model latency, provider/tool
failures, tokens, estimated cost, test pass rate, verification failures, recovery
success, approval wait, security findings. Repeatable golden engineering tasks;
measure actual correctness, not merely that a model responded.

## 16. Reliability and quality
Typed contracts, structured errors, explicit timeouts, bounded retries, idempotent
critical operations, transaction safety, worker isolation, graceful provider failure,
structured logs, health checks, backup/restore procedures. No production-readiness
claim without test + deployment evidence.

## 17. Stack
Python 3.12+/FastAPI/SQLAlchemy/PostgreSQL/Redis/pgvector; AEGIS-owned orchestration
interfaces with LangGraph evaluated (spike, Phase 3) for durable workflows; independent
verification; provider abstraction/registry/streaming/structured output/tool-call
normalisation/routing/fallback; React+TypeScript responsive PWA, dark/light themes;
Kotlin/Jetpack Compose Android; MCP, GitHub App, REST, webhooks, Playwright;
OpenTelemetry; Pytest/Playwright/contract/integration/Android tests.
Desktop/Tauri: **deferred** with Windows. Railway initially (trial — permanent host is
Samuel's decision), portable containers later.

## 18. Roadmap reconciliation
Supplied phases 0–9 map onto the existing `12_ROADMAP.md` 0–8 as: 0 audit/reset =
P0; 1 secure core = P1; 2 model intelligence = P2; 3 orchestration/specialists = P3
(+P7 team); 4 engineering modules = P4; 5 Sentinel = P4 basics → P7 full; 6 Digital
Twin = P4 v1 → P7 advanced; 7 cross-device = P6 (web/phone only); 8 Simulation Lab/
advanced = P7; 9 production hardening = P8. `12_ROADMAP.md` remains the sequencing
authority; each phase needs acceptance criteria + evidence and Samuel's approval
before the next is declared complete.

## 19. Deferred
Foundation-model training, unrestricted shell, autonomous production deploys,
always-on mobile voice, public plugin marketplace, premature microservices,
unbounded multi-agent collaboration, Windows/desktop client, A2A federation before
the internal runtime is reliable.

## 20. Definition of Done
Requirements documented; interfaces defined; authorisation implemented; error handling
implemented; tests written **and executed** (exact counts); security reviewed; docs
updated; independent verification complete; acceptance criteria satisfied. A successful
build alone does not establish that a feature works.
