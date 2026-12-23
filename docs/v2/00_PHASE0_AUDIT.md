# 00 — Phase 0 Audit (23 Dec 2026)
Base: `main` @ `95f9d154545e77d882fca607eb1c62a31ad5e9ee`. Branch: `aegis-v2`.
Method: static repo inspection + live-state records. **Tests were not re-executed in Phase 0**
(cloned-code execution-risk check); prior recorded results: backend 39 passed/1 skipped,
frontend 12/12, typecheck+build pass (v0.4.0). Clean-room reproduction is Phase 0 exit gate #1.

## Findings
| # | Finding | Evidence | Decision |
|---|---|---|---|
|1|README/CLAUDE stale: "no application code", Windows planned|README @95f9d15 vs backend/frontend/android trees|Rewritten in this package; Windows excluded|
|2|Docs lean/stale, disagree with code|docs/*.md 27–67 lines each, Milestone-0 era|`docs/v2/` authoritative; old docs historical|
|3|Gateway basic: sync complete(), simple fallback, no streaming/tool-calls/routing/cost|providers/gateway.py:64,111,179|Phase 2 rebuild, AEGIS-owned gateway|
|4|No agent runtime: task CRUD only|api/agent.py (29 lines)|Phase 3 durable task engine|
|5|Refresh token JS-readable (localStorage); access token sessionStorage|frontend/src/api.ts:41-61|Phase 1 per-device sessions + httpOnly cookie (needs same-site domain)|
|6|Live AI reply unproven: Railway NVIDIA key value not detected; stored-only banner|A32 screenshots 23 Dec|Samuel re-pastes key; then Gemini; verify banner+reply|
|7|Android unstable: crash loop, CI debug SHA-1 rotates, OAuth breaks|455a926 history|Fixed keystore in CI secrets before further APK work; PWA is primary mobile client|
|8|CI workflow for backend/frontend not pushed (connector lacks Workflows perm)|aegis-fix/.github/workflows/ci.yml local|Samuel pushes via web/phone; Phase 0 exit gate|
|9|Rate limiting in-memory/per-process/IP|core/ratelimit.py|Redis/shared limiter Phase 1/3|
|10|Railway trial + manual build-command dep list|railway.toml, dashboard|Permanent host decision before trial ends|
|11|Memory/voice/multi-agent/MCP: spec only|no retrieval/runtime code|Phases 3–7, in order, not all at once|

## Preserve
FastAPI/SQLAlchemy/Alembic foundation, approval-record design (arg-hash, expiry, single-use),
per-user file confinement, Google email-linking fix, security headers, PWA session/voice work,
provider-alias/whitespace hardening, honest stored-only behaviour.

## Phase 0 exit gates
1. Clean-env test reproduction (exact counts)  2. CI green on aegis-v2  3. Provider key live reply proven
4. Samuel approves decisions in DECISIONS.md  5. Permanent hosting/budget pick.
