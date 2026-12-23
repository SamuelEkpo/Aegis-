# 22 — Phase 8: Production Readiness (final phase)

Status: **Implemented on `aegis-v2`, not deployed. Version
`2.0.0-rc1`** (backend `app_version`/pyproject `2.0.0rc1`, frontend
package + `APP_VERSION`). Web PWA + Galaxy A32 only; no
Windows/desktop. Google verification is the next step after Phase 8.

## Backend platform decision: Rizzbase (Samuel, 23 Dec 2026)

Samuel directed: **"Use Rizzbase for backend."** Rizzbase is the
ADITH sibling company (Paul Adamu, founder); Rizzbase Cloud is on
the roadmap for 1 Jan 2027, and Samuel's recorded position is that
there is no conversion timeline until Paul delivers the Flutter
SDK / backend docs / org access.

Implemented honestly, without faking an integration:

- **Designated vs active**: config declares
  `BACKEND_PLATFORM_DESIGNATED=rizzbase` and
  `BACKEND_PLATFORM_ACTIVE=fastapi_railway_interim`. `/health` and
  `GET /api/v1/observability/backend-platform` report both.
- **Adapter interface** (`backend/core/backend_provider.py`):
  `BackendProvider` ABC, `FastApiInterimBackend` (active), and
  `RizzbaseBackend` — a stub/interface pending docs. It invents no
  endpoints, makes no network calls, and is feature-flagged off by
  default (`RIZZBASE_ENABLED=false`).
- **Env-only configuration**: `RIZZBASE_ENABLED`,
  `RIZZBASE_BASE_URL`, `RIZZBASE_PROJECT_ID`, `RIZZBASE_API_KEY`,
  `RIZZBASE_ENVIRONMENT`. No secrets in code; the key is never
  echoed in status output (tested).
- **Honest status**: `not_configured` (with the missing vars and
  gates listed) until real endpoint/credentials exist; even fully
  env-configured it reports `configured_unverified` — never
  live/healthy — until Rizzbase docs define a health contract and a
  real check passes.
- The existing FastAPI backend remains fully runnable; nothing in
  the request path depends on Rizzbase.

### Migration runbook: Railway/Postgres → Rizzbase (gated)

Do not start until **all** gates pass: (1) Paul delivers
SDK/backend docs, (2) org/project access granted, (3) documented
auth + health + data contracts, (4) Samuel approves cutover window.

1. Implement the documented contract in `RizzbaseBackend` behind
   the existing interface; add contract tests against a Rizzbase
   sandbox project (never prod first).
2. Data: export Postgres (`pg_dump`) / SQLite
   (`scripts/backup_restore.py backup`), map schema per Rizzbase
   docs, import into sandbox, verify row counts + checksums +
   integrity, run the full test suite against the sandbox.
3. Dual-run: point a staging PWA at Rizzbase backend, keep Railway
   live; compare `/health`, auth, approvals, task runtime.
4. Cutover: flip `RIZZBASE_ENABLED` + env vars, update PWA API
   base URL, monitor metrics/error rate; Railway stays as rollback
   for one release cycle, then decommission.
5. Record the cutover + evidence in `DECISIONS.md`. Until step 4
   is proven live, all status reporting stays `not_configured` /
   `configured_unverified`.

## Security assessment (adversarial suite)

`tests/test_phase8_hardening.py` (13 tests): cross-user authz
isolation across Phase 4–8 resources + owner-scoped metrics;
approval replay, stored-argument tamper (hash mismatch), cross-user
approve; prompt-injection-ish tool args (path traversal, absolute
paths, secret-exfil attempts, client approval flags ignored);
SSRF registration guard (metadata IP, loopback, RFC1918, localhost,
IPv6 loopback, non-allowlisted port, `file://`); rate limiting
429; emergency-stop bypass attempts via tools/specialist/MCP;
refresh-token reuse revoking the session + revoked access token;
oversized payloads (schema cap + body-size 413); SQLi/XSS strings
inert (parameterised queries, JSON responses, PWA has no
`dangerouslySetInnerHTML` — React text rendering); CORS (evil
origin not reflected), security headers, request-id propagation;
log redaction; Rizzbase honesty; pagination bounds; backup drill.

### Flaws found in Phase 7 state and fixed

- **Unbounded list endpoints** (tasks, conversations, approvals,
  sessions, devices, projects, notes, findings, MCP servers, A2A
  delegations, simulation runs) → bounded `limit`/`offset`
  (defaults 50–100, hard caps, 422 beyond).
- **No request-body size limit** → `BodySizeLimitMiddleware`
  (default 8 MiB, counts streamed bytes, 413). Chat content capped
  at 32k chars, task description 10k, steps ≤100, password ≤256.
- **Wildcard CORS methods/headers with credentials** → explicit
  method/header allowlists.
- **Conversation message count loaded all rows** → `COUNT`;
  chat history capped to most recent 200 messages.
- Version labels were stale/inconsistent (0.1.0/0.4.0) → 2.0.0-rc1.

## Observability

- `GET /api/v1/observability/metrics` — owner-scoped counts (tasks
  by status, pending approvals, conversations, memories, projects,
  unread notifications), provider health, backend-platform status.
  No admin role exists yet, so no cross-user aggregates.
- Request-id middleware: propagates a valid `X-Request-ID` or
  generates one; echoed on every response.
- Structured JSON request logs with secret redaction
  (`core/observability.structured_log_line`, tested).
- **OpenTelemetry: planned, not added** — no heavy dependency until
  a collector/host decision; request-id + structured logs are the
  seam.

## Backup / restore drill

`scripts/backup_restore.py`: SQLite export to a checksummed JSON
envelope (SHA-256 over canonical tables payload), restore refuses
checksum mismatch and overwrite, runs `PRAGMA integrity_check`.
Self-test (round-trip + tamper detection) runs in the test suite.
Postgres: `pg_dump`/`pg_restore` on Railway before any migration;
Rizzbase migration per runbook above.

## Deployment plan

- **PWA**: Vercel (existing), points at interim API.
- **Backend interim**: FastAPI on Railway (trial) — permanent-host
  decision still open; **designated backend: Rizzbase** (above).
- **CI**: `.github/workflows/ci.yml` is prepared locally but **not
  pushed** — the GitHub connector lacks Workflows permission.
  Samuel must push it (web/phone) for CI to run.

## Release checklist / gates remaining

- [ ] Provider key live reply proven (Railway NVIDIA key re-paste,
      then Gemini) — stored-only until then.
- [ ] A32 proof: PWA install + Google sign-in + real chat reply.
- [ ] CI workflow pushed by Samuel; CI green on `aegis-v2`.
- [ ] Rizzbase SDK/docs/org access from Paul; migration runbook.
- [ ] Google verification (next step after Phase 8).
- [ ] Permanent hosting/budget decision (Railway trial ends).
- [ ] httpOnly-cookie auth once a same-site domain exists
      (refresh token currently JS-readable — known residual risk).
- [ ] Shared (Redis) rate limiting before multi-instance scaling;
      in-memory limiter is per-process.
- [ ] Merge `aegis-v2` → `main` + deploy: Samuel's call, after
      the gates above. Nothing in Phase 8 deploys itself.

## Known limits (unchanged honesty)

Specialist assignment is rule-based; MCP is an HTTP manifest/call
surface, not a stdio server; A2A is card + inbox; Sentinel is
static pattern analysis (no CVE feed/DAST); Simulation Lab is
static analysis on a copy; voice approval is refused, wake word
not implemented; proactive checks are on-demand (no daemon);
memory retrieval is lexical BM25 (pgvector planned).
