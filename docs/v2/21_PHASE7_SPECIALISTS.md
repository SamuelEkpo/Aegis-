# 21 — Phase 7: Specialists, MCP/A2A, Sentinel Full, Simulation Lab

Status: **Implemented on `aegis-v2`, not deployed.** Web PWA + Galaxy A32
only; no Windows/desktop client. Google verification is after Phase 8.

## Phase 6 audit fixes included
- Sentinel fingerprint included the line number, so triage status was
  lost when code moved; rescan also deleted/recreated findings, losing
  ids and history. Fingerprints are now line-independent (occurrence
  indexed), rows are preserved across rescans, legacy rows match by
  (kind, rule, file), fixed/verified findings that reappear reopen, and
  findings absent from a covering profile are remediation-verified.
- `PlanStep` silently dropped `input_data` (only `arguments` was read);
  it is now accepted as an alias.

## What is implemented
- **Specialist registry** (`GET/PATCH /api/v1/agents`): architecture,
  backend, frontend, database, security, QA, devops, docs, performance,
  research — each with capabilities, a permission scope that is a subset
  of the Phase 1 allowlist (none holds `open_application`), a model
  policy (Phase 2 gateway routing; deterministic-rules fallback,
  labelled), and a step/time budget. Owners can disable an agent or
  shrink its budget; scope can never be widened by config.
- **Orchestration** (`POST /agents/assign`,
  `POST /agents/tasks/{id}/coordinate`): deterministic keyword/scope
  assignment of Phase 3 plan steps, sequential delegation chain with
  handoff records, same-target conflict detection, bounded delegations
  (cap enforced, max 20), emergency stop honoured, agent-run records
  with real budget consumption (assigned steps, measured elapsed),
  reconciliation summary, and an independent verifier
  (`POST /agents/runs/{id}/verify`, verifier ≠ executor enforced;
  evidence is real step statuses). Coordination records assignment; it
  does not execute tools — execution stays in the Phase 3 runtime /
  Phase 1 policy+approval path. Specialist direct execute
  (`POST /agents/{key}/execute`) checks scope first, then the exact
  policy/approval path. Profiler-lite aggregates recorded runs only.
- **MCP surface** (`/api/v1/mcp`): server-info, tool manifest with JSON
  schemas from the allowlist, and a call endpoint routed through
  policy/approval (client `approved`/risk flags are ignored — tested).
  External MCP servers are a metadata registry: https-only, no
  credentials, no IP literals/local/internal hosts, ports 443/8443;
  registration never fetches. Health check is explicit only,
  re-validates, requires all resolved IPs to be public, no redirects,
  3s timeout, bounded read.
- **A2A (partial)** (`/api/v1/a2a`): agent card (capabilities/skills, no
  secrets, authenticated) and a delegation inbox behind owner approval.
  Approval yields `accepted_not_executed`; no external federation or
  execution is claimed.
- **Sentinel full(er)**: scan profiles (full/quick/secrets/code/infra/
  dependencies), finding lifecycle open→triaged→fixed→verified/wontfix
  (legacy acknowledged/resolved/false_positive remain readable aliases,
  transitions validated), remediation-verification rescan diff
  (new/still-present/reopened/verified-gone), SCA-lite pin analysis with
  vulnerability status **unknown** (no CVE feed, no fake CVEs),
  container/IaC checks (Dockerfile root user/unpinned base/curl|sh,
  compose privileged/host-network/docker.sock, Terraform open ingress/
  public ACL), STRIDE threat-model checklist tied to scanned
  components/endpoints, and a dashboard aggregate API.
- **Simulation Lab** (`POST /api/v1/simulation/projects/{id}/run`):
  dependency-change simulation (manifest diff + importers + Phase 4
  impact graph) and config experiments on a disposable copy of the
  snapshot; original tree is hashed before/after and asserted
  unchanged; results are labelled `simulation`.
- **Voice** (`POST /api/v1/voice/command`): deterministic intents —
  create task (transcript→task pipeline, created not run), status, and
  approve/emergency-stop **refused** with UI-confirmation required
  (approval is never granted by voice, risk ≥ 3 included). Wake word
  remains **not implemented** and is labelled as such.
- **Proactive** (`/api/v1/proactive`): project-rescan-due,
  dependency-stale (unpinned; vuln status unknown), task-stale checks
  with owner enable/threshold config, evaluated on demand into the
  Phase 6 notification inbox with daily dedupe. **No background daemon
  is claimed.**
- Migration `20261223_phase7_specialists`; PWA Agents & Sentinel tab.
- Tests: `tests/test_phase7_specialists.py` (scope enforcement, verifier
  separation, delegation cap, MCP bypass blocked, SSRF guard, Sentinel
  lifecycle/rescan diff, line-move triage regression, simulation
  isolation, voice approval refusal, proactive dedupe, A2A gate).

## Honest limits
- Assignment/coordination is rule-based, not model reasoning; no fake AI
  output. Model content only via the Phase 2 gateway when configured.
- MCP surface is HTTP JSON manifest/call, not a stdio MCP server; no
  resources/prompts, no external tool execution. Health-check DNS
  rebinding TOCTOU residual: resolved IPs are checked, but the fetcher
  re-resolves.
- A2A is card + inbox only (planned/partial federation).
- Sentinel is static pattern analysis: findings are risks to review,
  not proven vulnerabilities. No SCA/CVE feed, no DAST, no exploitation.
- Simulation is static manifest/config analysis on a copy; nothing is
  built, run, or deployed.
- Profiler-lite is run-record aggregation, not CPU/memory tracing.
- Proactive checks need explicit evaluation (a future scheduler can
  call the endpoint); nothing runs in the background.
