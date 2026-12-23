# AEGIS

**Autonomous Executive & General Intelligence System**
**Direction (2.0): AI Engineering Operating System — phone/web first. No Windows client.**

Status: **PWA live on `main`; AEGIS 2.0 Phases 0–8 complete on branch `aegis-v2` at `2.0.0-rc1` (not deployed). Backend platform designated: Rizzbase (Samuel, 23 Dec 2026) — adapter stub, not_configured, gated on SDK/docs/org access from Paul Adamu; FastAPI/Railway is the active interim backend (`docs/v2/22_PHASE8_PRODUCTION_READINESS.md`).**
This README supersedes the Milestone 0 text that claimed "no application code yet" — that was false at main `95f9d15`.

## What exists today (verified in repo, 23 Dec 2026)
- FastAPI backend (`backend/`): auth (password + Google), rotating refresh, conversations/chat,
  tasks (create/list/cancel), devices, 8 allowlisted tools with server-side approval records, audit events,
  rate limiting, security headers, Alembic migrations, Railway deploy config.
- Provider gateway (`backend/providers/gateway.py`): NVIDIA NIM `z-ai/glm-5.3-flash` primary,
  Gemini `gemini-3.5-flash-lite` fallback, streaming + structured tool-call proposals + capability/health
  routing + usage accounting on `aegis-v2` (Phase 2, `docs/v2/16_PHASE2_INTELLIGENCE_GATEWAY.md`),
  env-only keys, honest stored-only reply
  when no provider is configured. **Live provider reply not yet proven** (Railway key value not detected).
- Agent runtime + engineering workspace + memory on `aegis-v2` (Phases 3–5, not deployed): durable
  task graph with approval pause/resume + verifier (`docs/v2/17_PHASE3_AGENT_RUNTIME.md`);
  owner-scoped projects with confined sandbox snapshots, Codebase X-Ray, Project DNA notes,
  Digital Twin v1, change-impact/regression mapping, Sentinel secret/SAST-lite findings
  (`docs/v2/18_PHASE4_ENGINEERING_WORKSPACE.md`); owner-scoped long-term memory with supersede
  correction, lexical BM25 retrieval with explained ranking (no embeddings — pgvector Planned),
  knowledge graph from project scans, verified-outcome ledger, bounded context assembly, and
  delta sync with version-conflict 409 (`docs/v2/19_PHASE5_MEMORY.md`). No repo cloning, no
  SCA/vulnerability feed.
- Device ecosystem on `aegis-v2` (Phase 6, not deployed): owner-scoped device registry
  (web/android only, fingerprint hash only), single-use hashed pairing codes with
  rate-limited redeem, hashed revocable device credentials, allowlisted device command
  queue (notify/status/sync/open-app request — no shell/accessibility) blocked by
  emergency stop, web↔phone session handoff (context reference only, never credentials),
  in-app notification inbox with task/approval hooks, and a bounded execution-job queue
  (server jobs via policy/approval with an honestly labelled inline worker stub; device
  jobs claimed by credential, results device-reported)
  (`docs/v2/20_PHASE6_DEVICE_ECOSYSTEM.md`). No push notifications, no background daemon,
  Android pairing code statically reviewed only — APK/A32 proof still pending.
- Specialists/MCP/A2A/Sentinel-full/Simulation on `aegis-v2` (Phase 7, not
  deployed): 10 specialist agents with code-defined permission scopes
  (subsets of the allowlist), deterministic assignment + bounded
  delegation chains with conflict detection, verifier≠executor, agent-run
  budget records; MCP-compatible manifest/call surface routed through
  policy/approval (client approval flags ignored) plus an SSRF-guarded
  external-server registry (metadata only, explicit health check); A2A
  agent card + approval-gated delegation inbox (partial — no federation
  or external execution); Sentinel scan profiles, lifecycle
  open/triaged/fixed/verified/wontfix with remediation-verification
  rescan diff, SCA-lite pin analysis (vulnerability status unknown, no
  CVE feed), container/IaC checks, STRIDE threat-model checklist,
  dashboard API; Simulation Lab on a disposable snapshot copy (original
  hash-asserted unchanged); deterministic voice commands (create
  task/status; approval by voice refused, wake word not implemented);
  on-demand proactive checks into the notification inbox (no daemon)
  (`docs/v2/21_PHASE7_SPECIALISTS.md`).
- React/Vite installable PWA (`frontend/`, v2.0.0-rc1 on aegis-v2): https://aegis-ebon-psi.vercel.app
  Google sign-in proven on Samuel's Galaxy A32 (23 Dec 2026); persistent session, conversation
  continuity, manual voice (SpeechRecognition/TTS). Refresh token is JS-readable in localStorage — known residual risk.
- Android Kotlin/Compose shell (`android/`): manual activation, SpeechRecognizer/TTS, encrypted token
  storage. APK crash-loop history; stable install/sign-in on A32 unconfirmed; CI debug SHA-1 unstable.
- Backend: https://aegis-production-883ac6d3.up.railway.app (`/health` healthy, trial hosting).

## What does NOT exist yet (specified, not implemented)
Model-reasoned multi-agent delegation (Phase 7 assignment is deterministic rules),
embedding/semantic memory retrieval (Phase 5 is lexical BM25 + graph;
pgvector Planned), MCP stdio server / external MCP tool execution and A2A
federation (Phase 7 is manifest/call + card/inbox only),
GitHub clone/PR engineering pipeline (Phase 4 workspace scans uploaded snapshots only),
httpOnly-cookie auth (opt-in code exists, off until same-site domain), always-on "Hey Aegis" wake word.
Advanced modules beyond the Phase 4–7 basics are Planned only: Multi-Path Reasoning, Model
Benchmarking, Digital Twin simulation,
Engineering Learning Intelligence use of the outcome ledger (`docs/v2/13_ADVANCED_MODULES.md`).

## Excluded
**Windows/desktop client: removed.** Samuel has no laptop (21 Dec 2026, reconfirmed 23 Dec).
`docs/WINDOWS_APPLICATION_SPECIFICATION.md` and `windows/` are superseded/deferred — do not build,
plan, or claim them until Samuel explicitly restores that stage.

## AEGIS 2.0 specification package
Authoritative: `docs/v2/` (00 audit → 13 advanced modules → 14 master architecture). The "Desktop Command Centre" is
integrated as a Web Command Centre (responsive large-screen PWA) — still no Windows client. Older `docs/*.md` are historical unless `docs/v2`
incorporates them. Implementation contract: `CLAUDE.md`.

## Governance
Product owner / final authority: Samuel Amos Ekpo. Controlled autonomy only: models propose
structured actions; policy authorises; executor performs; verifier proves with evidence.
Never claim proposed capabilities are implemented. Label Available / In development / Planned.
