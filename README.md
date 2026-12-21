# AEGIS

**Autonomous Executive & General Intelligence System**

**Status:** Draft (Milestone 0) — repository and engineering documentation foundation. No application code yet; nothing here is a working assistant.

AEGIS is a planned cross-platform personal AI assistant and autonomous agent for Android and Windows, working offline and online, with direct device access under explicit permission boundaries and approval before sensitive actions. Tagline (planned): *Your Intelligence. Your Devices. Your Command.*

## Planned capabilities (not implemented)

- Voice + text conversation, manual activation first, wake word ("Hey Aegis") later
- Multi-model intelligence behind a provider gateway (first: NVIDIA NIM GLM-5.3-Flash + Google Gemini; OpenAI/Anthropic/Grok later)
- Offline tier: local wake word, offline speech-to-text, Android TTS, local device intents
- Agent runtime: planner, tool router, policy engine, executor, verifier, audit trail
- Persistent, user-controlled memory and cross-device synchronisation
- Android client (Kotlin/Jetpack Compose) and Windows client (Tauri/React + local Python agent)

## Repository structure

```text
aegis/
├── CLAUDE.md            Project instructions for implementation agents
├── README.md
├── .gitignore
├── .env.example         Placeholders only, never real secrets
├── docs/                Specifications (Milestone 0, lean; deepened per milestone)
│   └── reviews/         Architecture, security, release reviews
├── backend/             Planned FastAPI backend (Sprint 01)
├── android/             Planned Android client
├── windows/             Planned Windows client + local agent
├── shared/              Planned shared contracts/types
├── scripts/             Planned developer scripts
└── tests/               Planned test suites
```

## How to run

Nothing to run yet. Sprint 01 (backend foundation) is the first runnable milestone; see `docs/IMPLEMENTATION_ROADMAP.md`.

## Governance

Product owner: Samuel Amos Ekpo. Private repository first. Security baseline in `docs/SECURITY_ARCHITECTURE.md`; decisions in `docs/DECISION_LOG.md`; progress in `docs/DEVELOPMENT_LOG.md`.
