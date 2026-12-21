# Threat Model

**Status:** Draft (Milestone 0)

## Purpose

Initial threat model; reviewed and expanded each milestone.

## Threat table

| Threat | Attack surface | Impact | Mitigation | Residual risk |
|---|---|---|---|---|
| Prompt injection via web/email/tool output | Model context, tool results | Unauthorised tool calls, data exfiltration | Policy engine independent of model, allowlists, argument validation, approval for Level 4 | Medium — novel injections possible |
| Stolen device/session token | Phone/laptop, API tokens | Impersonation, device control | Short-lived tokens, rotation/revocation, device credentials, pairing revocation | Medium |
| Malicious/compromised provider response | Model gateway | Bad plans, leaked context | Structured tool-call validation, redaction, provider isolation, audit | Medium |
| Credential leakage in logs/commits | Logging, git history | Account takeover | Secret redaction, .gitignore, placeholder .env.example, scanning | Low if enforced |
| Over-privileged tool execution | Executor, filesystem roots | Data loss, system damage | Allowlisted tools, authorised roots, timeouts, sandboxing, approvals | Medium |
| Eavesdropping via always-on microphone | Wake-word service | Privacy violation | Manual activation first, visible status, local wake word, battery/privacy testing | Medium |
| Memory poisoning / false memories | Memory service | Wrong actions, manipulation | User inspection/deletion, provenance, importance/retention controls | Medium |
| Sync conflict / replayed actions | Cross-device queue | Duplicate or stale actions | Idempotency keys, task state validation, expiry | Low–Medium |
| Supply-chain dependency compromise | Python/Android/Windows deps | Code execution | Pinned versions, justified dependencies, updates reviewed | Medium |
| Social engineering of approvals | Approval UI/voice | User approves harmful action | Clear approval summaries, risk labels, no approval by silence | Medium |

## OPEN DECISION

- Formal security review cadence and reviewer for 0.9 hardening.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
