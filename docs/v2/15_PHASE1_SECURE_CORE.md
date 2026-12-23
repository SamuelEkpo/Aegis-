# 15 — Phase 1 Secure Core (23 Dec 2026)

Branch `aegis-v2` only. `main` (live v0.4.0) untouched; no merge/deploy
without Samuel. No Windows work.

## Implemented (this phase)
- **Per-device sessions** (`user_sessions`): every sign-in (password or
  Google, optional `device_label`/`platform`) creates its own revocable
  session. Access tokens carry `sid`; revoking a session invalidates its
  access token immediately. Refresh rotation + reuse-revocation scoped
  to that session only — one device compromised/signed out no longer
  kills the others. `GET /auth/sessions`, `DELETE /auth/sessions/{id}`
  (404 for other users' sessions), `POST /auth/revoke-all`, logout
  (`/auth/revoke`) now revokes only the current device. Pre-Phase-1
  sid-less access tokens are rejected (sign in again). Legacy user-level
  refresh fields mirrored + honoured for backward compatibility.
- **Policy engine** (`backend/core/policy.py`): single decision point,
  risk 0–5, approval threshold risk>=3, risk 5 blocked, emergency-stop
  halt overrides everything. Tools route through it.
- **Emergency stop**: `POST/GET /tools/emergency-stop`,
  `POST /tools/emergency-stop/resume`; halted accounts get 423 on tool
  execute and on approval approve. PWA Devices tab shows sessions,
  per-session sign-out, and halt/resume.
- **Tamper-evident audit chain** (`backend/core/audit.py`): each event
  hashes prev hash + canonical content; `GET /auth/audit/verify` walks
  the chain and detects edits/forks/orphans. Tamper-evident, not
  tamper-proof (external anchoring = Phase 8).
- **Atomic approvals**: approve claims pending->executed with a
  conditional UPDATE; concurrent double-approve cannot re-execute.
  Approvals now record the requesting `session_id`.
- **httpOnly cookie support (opt-in, OFF by default)**:
  `AUTH_COOKIE_ENABLED` sets the refresh token as an httpOnly cookie
  and `/auth/refresh` accepts it. Stays off until a same-site domain
  exists (PWA Vercel + API Railway are cross-site; enabling now needs
  SameSite=None + CSRF review). Frontend still uses localStorage
  refresh until then — residual risk unchanged and stated honestly.
- **Rate limiter**: bounded key table (IP-spray memory cap). Still
  in-memory/single-instance; Redis/shared limiter required before
  multi-instance scaling.
- **Migration** `20261223_phase1_secure_core` (batch mode for SQLite,
  Postgres-compatible): user_sessions, users.execution_halted,
  audit hash columns, approval session FK.

## Evidence
- Baseline reproduced clean (Phase 0 gate #1): backend 39 passed,
  1 skipped before changes.
- After Phase 1: backend **47 passed, 1 skipped** (8 new tests in
  `tests/test_phase1_secure_core.py`); frontend **12/12**, typecheck +
  production build pass.
- Not tested: live Railway/Vercel deploy (branch only), A32 on-device,
  Postgres migration (SQLite alembic path exercised by prod-docs test),
  concurrent-approve race under real parallelism (atomic UPDATE is the
  mechanism; test covers sequential double-approve).

## Still open (Phase 1 exit gates)
1. CI green on `aegis-v2` — workflow file prepared but the GitHub
   connector lacks Workflows permission; Samuel pushes it via web/phone.
2. Provider key live reply proof (Railway NVIDIA value re-paste, then
   Gemini) — unchanged from Phase 0.
3. Samuel decisions: permanent host/budget, same-site domain (enables
   cookie auth + localStorage refresh removal), fixed Android keystore.
4. Merge/deploy `aegis-v2` only on Samuel's word; existing signed-in
   devices must sign in again after deploy (sid-less tokens rejected).
