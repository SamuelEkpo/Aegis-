# 20 — Phase 6 Android/device ecosystem (23 Dec 2026, `aegis-v2`)

Samuel's order: build/test/audit AEGIS 2.0 phases 4–8 sequentially on
`aegis-v2`, pushing each phase. Web PWA + Galaxy A32 phone only;
**no Windows/desktop** (no laptop). `main` untouched (live v0.4.0).
Spec: `08_DEVICE_INTEGRATION.md`, `10_UI_UX.md`, `12_ROADMAP.md`
(Phase 6 = web/phone command centres, handoff, remote execution),
`13_ADVANCED_MODULES.md`, `14_MASTER_ARCHITECTURE.md`.

## Phase 5 audit (baseline reproduced before changes)
Backend **91 passed, 1 skipped**, matching the Phase 5 report (commit
`e3b003d`, verified as the `aegis-v2` head before this phase). Two real
flaws found and fixed with regression tests
(`test_phase5_audit_regressions`):
- **Secret check missed stored fields**: memory create/update/correct
  checked content/title only, so a credential in `tags` or `source`
  (both stored and exported) slipped through; graph-entity `attributes`
  were unchecked too. All are now rejected 422, value never echoed.
- **Outcome ledger replay**: `POST /outcomes/from-task/{id}` could be
  called repeatedly, inflating the ledger and success-rate stats with
  duplicate records for one task. It is now idempotent per task.

## Implemented (real, tested)
- **Device registry** (`api/devices.py`, owner-scoped, cross-user 404):
  register web/android only (windows rejected 422 — excluded stage),
  name/platform, **fingerprint hash only** (clients send a sha256
  `fingerprint_hash`; a raw fingerprint is hashed server-side and never
  stored; only a 12-char prefix is ever returned), trust level
  (unverified/registered/paired/trusted), scoped permissions
  (notify/status/sync/open_app/execute_jobs), last-seen heartbeat with
  app version/battery, computed online (≤5 min), list/get/update/revoke.
  Registration is idempotent by fingerprint (the old endpoint created a
  duplicate row per tap).
- **Pairing**: owner creates a short-lived (10 min) single-use code
  (shown once, **hashed at rest**, atomic claim, platform-pinned,
  permission ceiling + trust level chosen by owner); the new device
  redeems unauthenticated — the code is the credential — with DB-backed
  failed-attempt rate limiting (10 failures/10 min per hashed IP → 429).
  Redeem issues a **device credential shown once, hashed at rest**,
  90-day expiry, revocable (revoke kills it immediately and cancels
  queued commands) and rotatable by the owner. Device endpoints use
  the `X-Device-Credential` header, never the user session.
- **Device commands queue**: closed allowlist only — `get_status` (r0),
  `notify` (r1), `sync_now` (r1), `open_app` request (r3, allowlisted
  app names, owner `confirmed=true` required). **No shell, no
  accessibility automation, no arbitrary intents.** Per-type payload
  validation (unknown keys rejected), secret-looking payloads refused,
  per-device permission check, policy check via `core/policy.py`,
  idempotency keys, 15-min default expiry, device poll dispatch +
  idempotent ack (same terminal ack replays, conflicting ack 409),
  owner cancel, audit on queue/dispatch/ack. **Emergency stop blocks
  both queueing (423) and dispatch** (poll returns `halted: true`,
  commands stay queued and expire).
- **Session handoff** web↔android: single-use expiring code (shown
  once, hashed, attempt rate-limited, owner-bound — another user's
  code is 404), transfers a **conversation/task context reference +
  bounded secret-checked note only, never credentials**; redeem
  attaches it to the redeeming session and returns the ids for the
  client to open. Revocable, listable.
- **Notifications**: in-app inbox (`/api/v1/notifications`),
  owner-scoped, read/unread/read-all/delete, optional device target,
  dedupe keys. Hooks wired: task completed/failed and approval-needed
  (agent runtime), approval-needed (tools execute), device paired,
  job completed/failed, server-job approval. In-app only — **no
  push/FCM/email delivery is claimed**.
- **Remote execution**: bounded job queue reusing Phase 3 semantics
  (status, attempts, lease, expiry, idempotency, audit). Server jobs
  execute allowlisted tools only through the Phase 1 policy/approval
  path: risk ≥3 creates an ApprovalRequest, the job waits
  `awaiting_approval`, and after approval adopts the captured result
  without re-executing. The server worker is an **honestly labelled
  inline stub** (`inline_server_worker_stub_no_background_daemon`,
  runs in-request via `run-next`/`run-server`) — no background daemon
  exists yet and none is faked. Device jobs require the
  `execute_jobs` permission (risk ≥3 needs owner confirmation), are
  claimed by device credential with a 5-min lease, completed
  idempotently, and their results are labelled **device-reported**,
  never server-verified.
- **PWA Devices tab** (Web/Mobile Command Centre): register this
  device (fingerprint hashed in-browser, raw install id never sent),
  pairing-code display, device list with trust/permissions/last-seen/
  battery, revoke, queue status/notify commands, handoff create/redeem
  (redeem reopens the conversation), notification inbox with
  unread count + mark read/all.
- **Android**: new `DeviceClient.kt` (pairing redeem, heartbeat,
  command poll/ack, client-side fingerprint hash; credential to be
  stored via the existing Keystore-backed `SecureTokenStore`). Static
  audit only — imports/deps match `build.gradle.kts`, no new
  dependencies. **APK not built here** (no JDK/Android SDK in this
  environment); compile/install on the A32 remains unverified, as
  before. API base behaviour unchanged (editable, HTTPS/loopback).
- **Migration** `20261223_phase6_devices` (device columns;
  `pairing_codes`, `code_attempts`, `device_commands`,
  `session_handoffs`, `notifications`, `execution_jobs`).

## Evidence
Backend **102 passed, 1 skipped** (11 new tests in
`tests/test_phase6_devices.py`: pairing flow/hash-only/heartbeat,
reuse/expiry/platform/permission ceiling, register idempotency +
isolation 404, revocation + credential rotation, command
allowlist/policy/poll/ack idempotency/expiry, permission + emergency
stop dispatch block, handoff single-use/isolation, notifications
read/unread/hooks, server+device execution jobs, pairing rate limit,
Phase 5 audit regressions). Frontend **14/14** tests, typecheck and
production build pass. Migration exercised on SQLite (upgrade to head
from a fresh database); Postgres unexercised.

## Honest limits / Planned (not implemented)
No push notifications (FCM/APNs/email) — inbox is pull-based; no
background worker daemon or queue broker (inline stub only); device
command/job results are device-reported, not verified; Android client
code is statically reviewed only, APK/A32 pairing unproven; no
WorkManager background polling, foreground service, wake word, screen
sharing/visual debugging, or offline command queue on-device; pairing
codes are bearer codes for 10 minutes (rate-limited, single-use) —
anyone holding one can pair a device with the granted permissions, so
treat them like passwords; credential expiry requires re-pair/rotate;
no live deploy — branch only. Google verification remains a later,
separate step after Phase 8 (not done here).
