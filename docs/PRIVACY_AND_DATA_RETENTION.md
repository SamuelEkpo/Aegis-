# Privacy and Data Retention

**Status:** Draft (Milestone 0)

## Purpose

User-controlled memory, redaction, retention, deletion.

## Principles

- Samuel owns his data; memory is inspectable, exportable, and deletable.
- Collect/store only what a feature needs; explicit retention periods per memory type.
- Redact sensitive information before sending context to external model providers.
- Secrets in platform secure storage / secrets manager, never in the database, logs, or docs.
- Microphone access only with visible status and user-enabled lifecycle; no invisible always-on listening.
- Notifications, contacts, location, files, and screen capture only with explicit consent/permissions.
- Device revocation removes that device's access; account deletion removes stored personal data per retention schedule.

## Retention (initial proposal, to confirm)

Conversations and memories retained until Samuel deletes them or sets expiry; audit events retained for security review; provider usage metadata retained without message content where practical.

## OPEN DECISION

- Exact retention periods and export format before 0.6 memory release.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
