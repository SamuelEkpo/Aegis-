# 18 — Phase 4 engineering workspace / Project DNA (23 Dec 2026, `aegis-v2`)

Samuel's order: build/test/audit AEGIS 2.0 phases 4–8 sequentially on
`aegis-v2`, pushing each phase. Web PWA + phone only; no Windows/desktop
(desktop = Web Command Centre). `main` untouched (live v0.4.0).

## Phase 3 audit (baseline reproduced before changes)
Backend **71 passed, 1 skipped** in a fresh venv from `backend/pyproject.toml`
pins, matching the Phase 3 report (commit `5625236`). No Phase 3 defects
found that block Phase 4; the per-user authorized-root confinement pattern
in `api/tools.py` (`_root`/`_safe`) is reused for project sandboxes.

## Implemented (real, tested)
- **Project registry** (`api/engineering.py`, owner-scoped, cross-user = 404):
  create/list/get/delete with name, description, optional http(s) `repo_url`.
  Files live only under `<authorized_root>/<user_id>/projects/<project_id>`;
  clients never supply a filesystem root. `repo_url` is recorded metadata —
  the server does **not** clone/fetch it in Phase 4. Text snapshots are
  uploaded via `POST /projects/{id}/files` (≤200 files, ≤4 MiB/request,
  relative paths confined; `..`/absolute rejected).
- **Context Engine / Codebase X-Ray** (`core/engineering.py`, pure static
  analysis — no code execution, no network): language detection (by
  extension, line counts), file inventory (capped), dependency manifests
  (`package.json`, `requirements*.txt`, `pyproject.toml`), FastAPI/Flask/
  Express route discovery, Python (AST) + JS/TS import graph with local
  resolution, circular-dependency detection (DFS), tech-debt indicators
  (TODO/FIXME/HACK/XXX, >500-line files, branch-count complexity heuristic),
  component grouping, structured profile with provenance + scan timestamp,
  hash-based incremental re-analysis (changed/added/removed/unchanged).
  Bounds: ≤2000 files, ≤512 KiB/file read, ≤16 MiB total, symlinks never
  followed, vendor/build dirs skipped.
- **Project DNA**: scan profile persisted on the project; notes CRUD
  (convention / known_issue / decision / note), owner-scoped.
- **Digital Twin v1**: `GET /projects/{id}/twin` returns component/file/
  dependency nodes + contains/imports edges + cycles as JSON.
  **Change-impact**: `POST /projects/{id}/impact` walks the reverse import
  graph (direct + transitive), reports affected components/endpoints,
  unknown files, and likely tests (regression intelligence).
- **Engineering suite basics**: dependency intelligence = pin analysis only
  (unpinned flagged; vulnerability/outdated status honestly `unknown` — no
  SCA feed, no fake data); API intelligence = endpoint inventory from scan;
  regression intelligence = impact → likely tests.
- **Sentinel basics**: secret detection (AWS/GitHub/provider keys, private
  key blocks, JWT literals, hardcoded credentials with placeholder
  exclusion) — **secret values are never stored or returned**, findings
  carry rule/file/line only; SAST-lite risky patterns (eval/exec,
  shell=True, os.system, pickle, unsafe yaml.load, dangerouslySetInnerHTML,
  innerHTML, SQL string formatting, verify=False) labelled `likely`, not
  confirmed. Findings persisted owner-scoped with severity/status
  (open/acknowledged/resolved/false_positive); triage status survives
  rescans via fingerprint.
- **Governance**: audit events for create/delete/upload/scan (no file
  content, no secrets in metadata); emergency stop blocks upload/scan (423).
- **Migration** `20261223_phase4_engineering` (projects, project_notes,
  sentinel_findings). **PWA**: Projects tab — create, upload a text file,
  scan, view summary/findings/DNA notes, add notes.

## Evidence
Backend **80 passed, 1 skipped** (9 new tests in
`tests/test_phase4_engineering.py`: CRUD + repo_url validation, ownership
isolation across every endpoint, upload confinement, X-Ray correctness +
incremental rescan, secret redaction + triage persistence, twin/impact,
DNA CRUD, emergency stop, placeholder/SAST unit cases). Frontend
tests/typecheck/build recorded in the delivery report.

## Honest limits / Planned (not implemented)
No GitHub clone/fetch or PR preparation; no isolated-worktree editing or
test execution; dependency vulnerability/outdated checking needs an SCA
feed (Phase 7 Sentinel full); SAST is regex-lite, not dataflow analysis;
Digital Twin is static structure only (no runtime/data-flow simulation,
Phase 7); no predictive bug detection, refactoring, DB/docs/release
intelligence yet; profile inventory capped at 500 entries in JSON;
Postgres migration unexercised (SQLite tests only); no live deploy, no
A32 verification — branch only. Uploaded snapshots are stored as-is in the
owner's sandbox (including any secrets the user uploads — Sentinel flags
them, it does not scrub the snapshot).
