# 19 — Phase 5 memory / knowledge graph / outcome ledger (23 Dec 2026, `aegis-v2`)

Samuel's order: build/test/audit AEGIS 2.0 phases 4–8 sequentially on
`aegis-v2`, pushing each phase. Web PWA + phone only; no Windows/desktop.
`main` untouched (live v0.4.0). Spec: `06_MEMORY.md`, `13_ADVANCED_MODULES.md`
(Knowledge Graph Memory, Engineering Learning Intelligence), `12_ROADMAP.md`.

## Phase 4 audit (baseline reproduced before changes)
Backend **80 passed, 1 skipped** in the Phase 4 venv from
`backend/pyproject.toml` pins, matching the Phase 4 report (commit
`9731438`, verified as the `aegis-v2` head before this phase). Two real
flaws found and fixed with regression tests:
- **Partial upload write**: `POST /engineering/projects/{id}/files`
  validated paths as it wrote, so a bad path late in the list left
  earlier files in the sandbox; `"."` also resolved to the sandbox
  directory itself. Now every path is validated before any file is
  written (`test_upload_rejected_atomically_no_partial_write`).
- **Digital Twin duplicate nodes**: the same dependency declared in two
  manifests produced duplicate node ids. Now deduplicated
  (`test_twin_dependency_nodes_deduplicated`).

## Implemented (real, tested)
- **Memory store** (`api/memory.py`, owner-scoped, cross-user = 404):
  kinds conversation/project/procedural/preference/decision/outcome;
  content, title, tags, optional project link (owner-validated),
  provenance (source + created_by user/agent), confidence, importance,
  timestamps, optional expiry (expired memories leave retrieval, stay
  inspectable). CRUD + inspection list filters (kind/tag/project).
- **Correction = supersede**: `POST /memories/{id}/correct` creates a new
  version and invalidates the old row (status superseded,
  `invalidated_at`); history is retained and walkable
  (`GET /memories/{id}/history`). Patching/correcting a superseded row
  is 409.
- **Deletion**: hard delete + content-free tombstone (delta sync) +
  audit event carrying only id/kind. Export (`GET /memories/export`,
  JSON, owner only) and delete-all (`DELETE /memories?confirm=true`).
- **Retrieval — honest lexical, no fake semantics** (`core/memory.py`):
  BM25 implemented locally over the owner's active memories, plus
  tag/title boosts, confidence/importance/recency factors, and
  kind/tag/project filters. Every result explains its ranking
  (`score_components`, matched terms, method label). There is **no
  embedding model and no external service**: the `embedding` column
  stays NULL and pgvector remains Planned for PostgreSQL. Nothing is
  labelled "semantic".
- **Knowledge graph**: persisted entities/relations with provenance +
  confidence, owner-scoped. `POST /graph/projects/{id}/ingest` extracts
  project/component/file/dependency/endpoint nodes and
  contains/imports/depends_on/declares_dependency/exposes edges from the
  Phase 4 scan profile; re-ingest is idempotent and prunes stale
  scan-derived rows (memory links to pruned entities cascade away).
  Manual entity/relation create/delete; memory→entity and
  memory→memory links; bounded BFS neighbors (depth ≤3) and shortest
  path (≤6 hops), undirected traversal with edge direction preserved.
- **Outcome ledger**: verified outcomes only — evidence or a sha256
  `evidence_hash` is required (evidence content is hashed, never
  stored); task-linked records must match the Phase 3 task's
  completed/failed status; `POST /outcomes/from-task/{id}` derives the
  verdict from the task's own result. Stats (total, success rate,
  by-tool, by-approach) are computed from real records only; an empty
  ledger reports `null`, never a fabricated rate. No retraining,
  prompt/policy mutation, or self-generated ground truth is driven
  from the ledger (Phase 7 use, per spec).
- **Context assembly** (`POST /context`): ranked memories + graph facts
  for a query/project inside a character budget (200–20,000), with
  provenance on every item, redaction applied, truncation labelled,
  approximate token count reported.
- **Privacy / poisoning defence**: secret-looking content (Phase 2
  redactor patterns + Sentinel/AWS shapes) is **rejected on write**
  (422, value never echoed or stored). Memories are created only via
  explicit authenticated API writes — there is no silent extraction
  from chat or untrusted content in Phase 5.
- **Cross-device sync**: memories are server-side, so per-device
  sessions (Phase 1) already share one store across PWA and phone.
  `GET /memories/sync` is a delta endpoint (opaque cursor over
  updated memories incl. superseded invalidations + deletion
  tombstones, paged). Writes use optimistic concurrency:
  `PATCH` requires `expected_version`; a stale device gets **409**,
  never a silent overwrite (last successful write wins).
- **Migration** `20261223_phase5_memory` (extends `memories`; adds
  `memory_tombstones`, `graph_entities`, `graph_relations`,
  `outcome_ledger`). **PWA**: Memory tab — search (labelled lexical
  BM25), create with kind, list with provenance/version/score, delete,
  verified-outcome count/success rate.

## Evidence
Backend **91 passed, 1 skipped** (9 new tests in
`tests/test_phase5_memory.py`: CRUD/isolation/provenance, BM25 ranking +
filters + explanation, supersede/history, secret rejection, deletion/
tombstone/export/delete-all, delta-sync cursor + version conflict,
graph ingest/neighbors/path/isolation + memory link + context facts,
outcome verification + ledger stats, expiry + context budget; plus the
2 Phase 4 audit regressions). Frontend **13/13** tests, typecheck and
production build pass. Migration exercised on SQLite (upgrade to head
from a fresh database); Postgres unexercised.

## Honest limits / Planned (not implemented)
No embeddings/pgvector/semantic search (lexical BM25 + graph only —
synonym/paraphrase recall is limited); no automatic memory extraction
from conversations and no agent self-writing loop (explicit API writes
only, by design); retrieval scans up to 5,000 owner memories in-process
(no inverted index yet); graph ingest is capped by the Phase 4 profile
inventory (500 files/endpoints/dependencies); outcome ledger records
and reports only — learning/routing changes are Phase 7 and need
Samuel's approval; sync is pull-based delta (no push/websocket, no
offline write queue or merge beyond version-check 409); no live deploy,
no A32 verification — branch only.
