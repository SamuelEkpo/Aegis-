# Security Architecture

**Status:** Draft (Milestone 0)

## Purpose

Mandatory security baseline for an agent with device access.

## Baseline principles (14)

1. Least-privilege access everywhere.
2. Explicit tool allowlists; no tool runs unless registered and permitted.
3. Server-side authorisation before execution, not merely UI checks.
4. Typed, validated tool arguments; reject malformed or out-of-scope input.
5. No unrestricted shell execution.
6. No unrestricted filesystem access; explicitly authorised roots only.
7. No hard-coded secrets; secrets out of code, logs, docs, commits, fixtures; platform secure storage; redaction before external providers.
8. Explicit user authorisation for high-impact actions (money, deletion/irreversible change, sensitive messages/publishing, privilege escalation, sensitive access outside an existing grant).
9. Prompt-injection protection: untrusted content/tool output never overrides policy.
10. Sensitive-data redaction before sending to external providers.
11. Execution timeouts, resource limits, and isolation/sandboxing.
12. Audit logging of sensitive agent actions, protected from ordinary modification.
13. Task cancellation and emergency stop.
14. AEGIS can never grant itself additional permissions or bypass its own controls.

## Identity and sessions

Argon2id password hashing, short-lived access tokens, refresh-token rotation/revocation, device-specific credentials, authenticated/time-limited/revocable device pairing, TLS for network communication, encryption at rest for sensitive data.

## Autonomy risk levels

| Level | Example | Policy |
|---|---|---|
| 0 | Answer questions | Automatic |
| 1 | Open apps, read permitted files | Automatic |
| 2 | Create documents, edit project files | Automatic with recovery |
| 3 | Install software, run scripts, change settings | Policy-controlled |
| 4 | Delete important data, transfer money, send sensitive messages | Explicit approval |
| 5 | Unauthorised access, credential theft, destructive activity | Blocked |

Documenting controls does not make the system secure; controls require implementation, security tests, and review (see `reviews/SECURITY_REVIEWS.md`).

## OPEN DECISION

- Secrets manager choice for cloud deployment.
- Biometric unlock approach (native platform authentication only).

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
