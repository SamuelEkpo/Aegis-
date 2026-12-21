# Testing Strategy

**Status:** Draft (Milestone 0)

## Purpose

Unit, integration, security, and end-to-end testing; honest result reporting.

## Unit tests

Configuration loading, authentication, provider adapters (mocked), model routing/failover, conversation handling, task-state transitions, permission enforcement, tool argument validation.

## Integration tests

Database connectivity and migrations, conversation persistence, authentication/authorisation, provider failover, Redis connectivity where supported, device registration/pairing.

## Security tests

Invalid credentials, expired sessions, unauthorised device access, prompt injection, tool-permission bypass, malicious tool arguments, sensitive-data leakage, email-enumeration checks, approval bypass attempts.

## End-to-end

User submits command → API receives it → provider selected → response generated → response validated → conversation persisted → audit written → user receives response. Later: cross-device handoff and offline-intent scenarios on the real Galaxy A32.

## Reporting standard

Separate Implemented / Unit-tested / Integration-tested / Tested on target device / Not tested / Blocked. Report exact commands and actual results; never invent passes; never remove tests to make a build green.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
