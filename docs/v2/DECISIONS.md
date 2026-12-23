# Decisions (append-only)
- 2026-12-21 Windows/laptop stage removed (no laptop). 2026-12-23 reconfirmed: no Windows in 2.0.
- 2026-12-23 Phase 0 approved by Samuel ("Proceed"): audit, reconcile docs, spec package, `aegis-v2` branch.
- Proposed (Samuel to confirm): engineering-OS identity; LangGraph vs Agents SDK spike in Phase 3;
  MCP first, A2A later; personal-first; permanent host/budget; same-site domain for httpOnly cookies.
- 2026-12-23 Advanced modules integrated into spec (Samuel: "Still integrate it since it
  works on web as well"): Digital Twin, Sentinel, Engineering/Learning Intelligence,
  Context Engine, Multi-Path Reasoning, Knowledge Graph, Model Benchmarking, engineering
  suite, AI Engineering Team, Simulation Lab — all Planned, phased per
  `13_ADVANCED_MODULES.md`. "Desktop Command Centre" = Web Command Centre (responsive
  PWA); Windows/native desktop remains excluded until Samuel restores it.
- 2026-12-23 Master Architecture & Feature Expansion Specification integrated as
  `14_MASTER_ARCHITECTURE.md` (Samuel forwarded it for the rebuild): layers A–H,
  intelligence/engineering modules, runtime lifecycle, Sentinel, Digital Twin,
  Engineering Team, Simulation Lab, governance/risk/emergency-stop, integrations,
  data/observability, Definition of Done — all Planned. Windows/desktop/Tauri and
  IDE clients in the supplied text are deferred/excluded (web/phone only; Web
  Command Centre instead); supplied phases 0–9 reconciled onto `12_ROADMAP.md` 0–8.
- 2026-12-23 Phase 1 secure core approved by Samuel ("Alright proceed"):
  per-device sessions, policy engine, emergency stop, audit hash chain,
  atomic approvals, opt-in httpOnly cookie (off until same-site domain).
  Detail + evidence: `15_PHASE1_SECURE_CORE.md`. No Windows.
- 2026-12-23 Phase 2 intelligence gateway approved by Samuel ("Continue the
  project update"): streaming, structured tool-call proposals (never executed
  by gateway), capability/health routing + circuit breaker, usage accounting,
  redaction/context budget, benchmark harness. Detail: `16_PHASE2_INTELLIGENCE_GATEWAY.md`.
  Live provider reply still unproven (Railway key re-paste pending). No Windows.
- 2026-12-23 Backend platform: Samuel directed "Use Rizzbase for backend."
  Rizzbase (ADITH sibling, Paul Adamu founder; Rizzbase Cloud roadmap
  1 Jan 2027) is the designated backend platform in config/docs/deployment
  plan, behind a feature-flagged-off adapter interface
  (`backend/core/backend_provider.py`, RIZZBASE_* env vars, status
  not_configured). No live integration claimed and no endpoints invented:
  conversion is gated on Paul delivering SDK/backend docs/org access, per
  Samuel's recorded position. FastAPI on Railway remains the active
  interim backend; Vercel hosts the PWA. Migration runbook:
  `22_PHASE8_PRODUCTION_READINESS.md`. No Windows.
- 2026-12-23 Phase 8 production readiness (final phase) implemented on
  aegis-v2, version 2.0.0-rc1, not deployed. Google verification next.
