# AEGIS — Implementation Contract (2.0 Phase 0)

Owner/final authority: Samuel Amos Ekpo. Identity: AI Engineering Operating System,
personal-first, phone (Galaxy A32) + web PWA first. **No Windows/laptop stage** until Samuel restores it.

## Read first
`docs/v2/00_PHASE0_AUDIT.md`, then the spec for your phase; advanced modules: `docs/v2/13_ADVANCED_MODULES.md`; master architecture: `docs/v2/14_MASTER_ARCHITECTURE.md` (Windows/desktop references therein are deferred) (all Planned, phased — never build them ahead of their phase gates). Older docs are historical on conflict;
log conflicts, do not silently redefine. Decisions: append to `docs/v2/DECISIONS.md`.

## Hard rules
- Label Available / In development / Planned honestly; no fake stats, replies, or test results.
- Models never execute unrestricted OS/shell/filesystem/messaging actions. Structured tool calls →
  policy engine → approval (action-bound, single-use, expiring) → executor → verifier with evidence.
- Initial tool allowlist only (8 tools in README/audit); new tools/permissions/integrations need Samuel's approval.
- No secrets in code/chat/logs; env/vault only; separate labelled key per device/service; Never Expire where offered.
- No commit on a summary: audit diff + exact test counts; preview before any push that deploys.
- Preserve `main` (v0.4.0 live). 2.0 work on `aegis-v2`; no merge/deploy without Samuel.
- A32 is a lightweight client, never a large-model host. Manual voice first; wake word is a measured experiment.
- Railway build command manually lists backend deps — new deps go in `backend/pyproject.toml` AND there,
  or remove the custom command (Phase 1 decision).

## Workflow
Inspect → plan → implement smallest slice → test (exact counts) → inspect diff → document → report
Implemented / Unit / Integration / On-device / Not tested / Blocked separately.

- Sentinel/DAST only against explicitly authorised targets; Digital Twin/benchmark/learning
  claims need dated evidence; learning uses verified outcomes only, no silent self-modification.
