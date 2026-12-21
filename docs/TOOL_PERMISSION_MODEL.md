# Tool Permission Model

**Status:** Draft (Milestone 0)

## Purpose

Allowlisted tools, risk levels, and approval policy.

## Initial allowlist (first release)

`get_system_status`, `list_authorized_files`, `search_authorized_files`, `open_application`, `create_text_document`, `read_project_metadata`, `create_reminder`, `get_device_information`.

Each tool requires: typed input schema, typed output schema, permission requirement, server-side input validation, execution timeout, audit policy, tests for success and failure.

## Explicitly not in the initial release

Unrestricted shell execution, arbitrary filesystem access, unrestricted message sending, financial operations, privilege escalation.

## Permission policy

Risk levels 0–5 as defined in `SECURITY_ARCHITECTURE.md`. Level 4 requires explicit user approval regardless of model confidence. Level 5 is blocked. Approvals are clear, specific, and never inferred from silence. AEGIS cannot expand its own permissions; new tools/permissions require Samuel's approval and a decision-log entry.

## OPEN DECISION

- Which allowlisted tools ship on Windows (0.3) vs Android (0.4) first, pending Samuel's first five daily tasks.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
