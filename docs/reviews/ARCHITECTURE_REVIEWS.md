# Architecture Reviews

**Status:** Draft (Milestone 0)

## Purpose

Independent architecture review findings and their disposition.

## 2026-12-21 — Edith partner review of ChatGPT specification

Findings (all accepted by Samuel, recorded as amendments in `../DECISION_LOG.md`):
1. Providers: OpenAI/Anthropic first assumed paid keys Samuel lacks → NVIDIA NIM GLM + Gemini first behind the same gateway.
2. Offline underplayed vs Samuel's offline+online requirement → explicit offline tier added.
3. PostgreSQL/Redis/Docker unrealistic in Termux on Galaxy A32 → SQLite + in-process queue locally, cloud stack later.
4. 25 deep docs before code risks stall → lean Milestone 0 docs, deepen per milestone.
5. 22-week timeline assumes a team → sequence with quality gates, not dates.
6. Android wake-word/accessibility constraints understated → manual activation first, supported APIs/intents only.
7. First user tasks undefined → OPEN DECISION for Samuel's first five daily tasks.
8. "Aegis" name used by other products → trademark/domain check before public launch.

Strengths confirmed: security model (propose/authorise/execute/verify), provider abstraction, modular monolith, honest verification reporting, docs-first Milestone 0.

No claim is made that ChatGPT reviewed any code; it authored the input specification Samuel supplied.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
