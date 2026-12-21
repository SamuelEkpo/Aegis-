# Decision Log

**Status:** Draft (Milestone 0)

## Purpose

Architecture and product decisions with rationale and consequences. Newest last.

## 2026-12-21 — Project founded as AEGIS

Decision: Samuel chose the name **AEGIS** (Autonomous Executive & General Intelligence System) for a Siri/Bixby-like cross-platform autonomous assistant for his phone and laptop, offline and online, with direct device access and approval before sensitive actions. AetherMind restructure paused the same day; AEGIS is an independent product with its own repository and security boundaries.
Consequences: separate repo, credentials, database, and docs; no merging with Sterling/ADITH/AetherMind/SentinelDesk identities.

## 2026-12-21 — Spec source and review

Decision: ChatGPT-generated master specification, blueprint v0.1.0, Claude Code instructions, and Milestone 0 plan supplied by Samuel are the governing input. Edith reviewed as partner; Samuel asked Edith to handle the project herself. Amendments below were approved in that review.
Consequences: spec followed except where amendments record resource-driven changes.

## 2026-12-21 — Amendment 1: first providers NVIDIA NIM + Gemini

Decision: first providers are NVIDIA NIM (GLM-5.3-Flash, free, key in use) and Google Gemini (existing Google route), behind the provider gateway. OpenAI, Anthropic, xAI Grok adapters later when keys/budget exist.
Rationale: original spec assumed paid OpenAI/Anthropic keys Samuel does not have; gateway abstraction keeps architecture unchanged.
Consequences: chat can truly run in Sprint 01 at zero provider cost.

## 2026-12-21 — Amendment 2: explicit offline tier

Decision: offline tier is a first-class requirement — local wake word, offline STT, Android TTS, local intents (open app, torch, reminder, call) without internet; cloud only for reasoning.
Rationale: Samuel required offline + online; original spec was cloud-heavy.
Consequences: voice milestone includes on-device benchmarking on the Galaxy A32.

## 2026-12-21 — Amendment 3: SQLite + in-process queue locally

Decision: Sprint 01 uses SQLite and an in-process queue locally; PostgreSQL + pgvector, Redis, and Docker arrive when the backend moves to cloud/laptop-supported environments. Schema designed portable.
Rationale: PostgreSQL/Redis/Docker do not run properly in Termux on the A32.
Consequences: zero-cost local start; migration path preserved via Alembic/SQLAlchemy.

## 2026-12-21 — Amendment 4: lean docs in Milestone 0

Decision: keep the full documentation tree, fill each document lean in Milestone 0, deepen only when its milestone arrives.
Rationale: 25 deep specifications before code risks weeks of writing without a working core.
Consequences: OPEN DECISION markers track unresolved items honestly.

## 2026-12-21 — Amendment 5: roadmap is sequence, not dates

Decision: the 22-week roadmap and 0.1–1.0 releases are an indicative sequence with quality gates, not guaranteed deadlines.
Rationale: solo development alongside school and parallel projects.
Consequences: progress judged by verified milestones, not calendar.

## 2026-12-21 — Amendment 6: Android manual activation first

Decision: manual activation first, wake-word prototype later; supported Android APIs/intents only; no unrestricted Accessibility Service automation.
Rationale: Android foreground-service/microphone restrictions and Play policy on accessibility automation.
Consequences: honest capability limits; battery/privacy testing before always-listening claims.

## 2026-12-21 — Amendment 7: private GitHub repository first

Decision: AEGIS repository starts private; opened only by Samuel's later explicit decision.
Rationale: personal assistant with device-access and security architecture.
Consequences: Milestone 0 committed locally; GitHub creation/push handled separately by parent agent.

## Standing decisions from the spec

Modular monolith first; model proposes tool calls, policy engine authorises, executor acts, verifier checks with evidence; risk levels 0–5 with Level 4 approval and Level 5 blocked; initial tool allowlist only; Termux/FCC experimental; honest Available/In development/Planned labels.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
