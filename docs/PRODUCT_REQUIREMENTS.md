# Product Requirements

**Status:** Draft (Milestone 0)

## Purpose

User-facing requirements and acceptance thinking for the first releases.

## Primary user

Samuel, on his Galaxy A32 (Android) and Windows laptop. Single-user first; multi-user is out of scope for early releases.

## Functional requirements (planned, by release)

- 0.1: text conversation with at least two providers, persisted history, auth, device registration, audit log.
- 0.2: structured task plans, allowlisted tools, policy checks, verification, cancellation.
- 0.3: Windows local agent — authorised file/app operations, system status, reminders.
- 0.4: Android app — manual activation, supported device intents, notifications with consent, reminders.
- 0.5: voice pipeline and wake-word prototype; offline STT/TTS tier.
- 0.6: persistent memory with inspection/deletion controls.
- 0.7: device pairing and cross-device task handoff/sync.
- 0.8: scheduled/background controlled autonomy with recovery.
- 0.9: security and performance hardening. 1.0: initial production release.

## Non-functional requirements

- Offline basic commands must work without internet (see voice/offline spec).
- Sensitive actions always require explicit approval, regardless of model confidence.
- Every sensitive action is auditable; task success requires observable evidence.
- Battery/resource impact measured on the Galaxy A32 before any always-listening feature.
- No fake capability claims; honest Available/In development/Planned labels.

## Out of scope initially

Unrestricted shell execution, arbitrary filesystem access, unrestricted messaging, financial operations, general-purpose Accessibility Service automation, hosting large models on the phone, training a foundation model.

## OPEN DECISION

- First five daily tasks Samuel wants (blocks prioritising 0.3/0.4 tool order).
- Voice personality/name presentation beyond "Aegis".

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
