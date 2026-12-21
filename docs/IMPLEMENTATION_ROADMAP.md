# Implementation Roadmap

**Status:** Draft (Milestone 0)

## Purpose

Indicative 22-week sequence and release milestones — planning estimates, not guaranteed deadlines.

## Sequence (weeks are indicative order, not dates)

| Phase | Indicative weeks | Focus |
|---|---|---|
| 1 Foundation | 1–2 | Repo, backend foundation, auth, database, device identity, API contracts |
| 2 Intelligence Core | 3–4 | Model gateway, multi-provider, conversation, context, fallback |
| 3 Agent Runtime | 5–6 | Planner, tool registry, executor, persistence, verification, recovery |
| 4 Desktop Agent | 7–8 | Windows app, local agent, files, app launching, terminal-adjacent, browser |
| 5 Android Agent | 9–11 | Kotlin app, voice interface, manual activation, wake-word prototype, device integrations |
| 6 Voice Intelligence | 12–13 | STT, wake word, TTS, continuity, interruption handling |
| 7 Memory and Sync | 14–15 | Long-term memory, pairing, real-time sync, handoff, offline queue |
| 8 Advanced Autonomy | 16–18 | Parallel agents, scheduled tasks, monitoring, self-recovery, project intelligence |
| 9 Security/Optimisation | 19–20 | Security audit, permission testing, sandbox hardening, battery/resource testing |
| 10 Release | 21–22 | End-to-end testing, packaging, production infrastructure, documentation |

Solo development alongside school and other projects means real duration will differ; sequence and quality gates govern, not the calendar.

## Releases

0.1 backend/multi-model foundation · 0.2 agent runtime · 0.3 Windows client · 0.4 Android client · 0.5 voice/wake word · 0.6 persistent memory · 0.7 device sync · 0.8 advanced controlled autonomy · 0.9 security hardening · 1.0 initial production release.

## Sprint 01 (0.1) definition of done

Backend starts; database connects; migrations run; auth works; NVIDIA NIM and Gemini configurable independently; provider failure handled with failover; conversations persisted; API validation works; tests pass; no credentials in logs or source control. Demo: "Hey Aegis, what can you help me accomplish today?" → command received, context retrieved, provider selected, response generated and persisted, operation audited.

## Quality gates

Model-routing correctness, task success rate, interrupted-task recovery, wake-word false positives, recognition accuracy, sync consistency, memory relevance, unauthorised-action rejection, resource/battery impact, security/privacy controls. Success requires observable evidence.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
