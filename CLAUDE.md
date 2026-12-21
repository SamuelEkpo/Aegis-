# AEGIS — Claude Code Project Instructions

**Status:** Draft (Milestone 0)

## Project identity

- Project: **AEGIS — Autonomous Executive & General Intelligence System**
- Product: cross-platform AI personal assistant and autonomous agent (Android + Windows, offline + online)
- Product owner and final decision authority: Samuel Amos Ekpo
- Implementation: Claude Code (Samuel's phone FCC terminal) is the implementation engineer; Edith is architecture partner, reviewer and verifier; Samuel is final authority
- Architecture/independent review input: ChatGPT material Samuel supplies — assess findings against actual code; never claim ChatGPT reviewed code Samuel did not supply
- Initial development environment: Termux + Ubuntu (proot-distro) on Samsung Galaxy A32 4G, Android 13, One UI 5.1; Edith build environment: Linux

AEGIS is an independent product. Do not merge its identity, repository, credentials, databases, or security boundaries with other projects (Sterling, ADITH, AetherMind, SentinelDesk, Corvo).

Prioritise reliability, privacy, security, transparency, and user control over apparent autonomy. Label capabilities honestly: Available / In development / Planned. Never claim proposed capabilities are implemented.

## Authority and change control

Samuel approves: architecture changes, security-policy changes, new permissions/integrations, sensitive data access, destructive or irreversible operations, production deployments/releases. Silence is not consent.

- Inspect the repository and relevant `docs/` before changing anything.
- If code conflicts with a specification, identify the conflict before changing either.
- Do not silently redefine requirements or make major architectural changes; log architecture decisions in `docs/DECISION_LOG.md`.
- No whole-project rewrites in one task, no speculative features outside the current milestone, never remove tests or weaken validation to make a build pass, never invent test results, no silent public API contract changes, no credential commits, no destructive Git operations without explicit approval, no system packages/device settings without explaining impact and obtaining approval.
- Keep `docs/DEVELOPMENT_LOG.md` current.

## Approved directions

- Android: Kotlin + Jetpack Compose. Manual activation first; supported APIs/intents only; no unrestricted Accessibility Service automation.
- Windows: Tauri + React UI, local Python agent service.
- Backend: Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, Alembic. Modular monolith first, clear module boundaries, no premature microservices.
- Database: SQLite locally in Sprint 01; PostgreSQL + pgvector when backend moves to cloud. Redis coordination and Docker Compose where supported — not assumed on the phone.
- Providers: provider abstraction from day one, never hard-code one vendor, API keys, or configurable model IDs. First providers: NVIDIA NIM (GLM-5.3-Flash) + Google Gemini (keys Samuel has). OpenAI, Anthropic, xAI Grok adapters later behind the same interface. Adaptive routing, controlled fallback, capability/latency/cost/privacy-aware selection.
- Offline tier is explicit: local wake word (openWakeWord candidate), offline speech-to-text (Whisper tiny/base or Vosk candidate), Android TTS, local intents (open app, torch, reminder, call) with no internet. Cloud models for reasoning. The Galaxy A32 never hosts large models.
- Hybrid local + cloud execution. Models propose structured tool calls; they never directly execute unrestricted operating-system commands. Policy engine authorises, executor performs, verifier evaluates outcomes with observable evidence.

## Security rules (mandatory)

Security overrides convenience and speed. See `docs/SECURITY_ARCHITECTURE.md` for the 14 baseline principles. In short: least privilege, explicit tool allowlists, server-side authorisation and argument validation, no unrestricted shell/filesystem/messaging, no hard-coded secrets, explicit authorisation for high-impact actions (money movement, deletion/irreversible modification, sending sensitive messages/publishing, privilege escalation, sensitive files/accounts outside an existing grant), prompt-injection protection, sensitive-data redaction before external providers, authorised filesystem roots only, timeouts/resource limits/isolation, audit logging, cancellation and emergency stop. AEGIS must never grant itself additional permissions. No unauthorised access, credential theft, destructive operations, stealth, or security-control bypasses.

Initial tool allowlist only: `get_system_status`, `list_authorized_files`, `search_authorized_files`, `open_application`, `create_text_document`, `read_project_metadata`, `create_reminder`, `get_device_information`. Each tool: typed input/output schema, permission requirement, validation, timeout, audit policy, success and failure tests.

## Termux / device rules

- POSIX-compatible commands; no root; no protected Android system locations; project files in accessible workspace.
- Do not assume Docker, PostgreSQL, Redis, Android Studio, or Windows APIs are available on the phone.
- Claude Code/FCC on Termux is experimental, not an officially supported platform; verify what actually works and record limitations in `docs/ENVIRONMENT.md`.
- Android app must respect background execution, microphone, notification, and foreground-service restrictions. Native Android/Windows builds may require supported development environments.

## Engineering standards

Clear module boundaries, explicit types and validation, dependency injection where it improves testability, business logic independent of provider SDKs and UIs, structured JSON logging (never log secrets, tokens, passwords, or sensitive message content), database migrations for schema changes, idempotency where appropriate, timeouts/retries/cancellation/partial-failure handling, environment-driven validated configuration, pinned and documented dependency versions, tests for security-sensitive behaviour, justify every new dependency.

## Workflow for every task

Inspect → Understand → Plan → Implement → Test → Inspect diff → Document → Report.

## Verification and reporting

Never say a feature works merely because code was written. Report separately: Implemented / Unit-tested / Integration-tested / Tested on target device / Not tested / Blocked by environment. Every report includes files changed, important decisions, commands executed, actual test results and failures, security considerations, known limitations, recommended next task. No production-readiness claims without evidence.

## Current strategy

Build incrementally. Milestone 0 is repository and engineering documentation foundation only — no backend, Android app, Windows app, AI gateway, voice system, or autonomous agent code. No unrestricted device automation, autonomous messaging, financial operations, or arbitrary command execution in early milestones. The 22-week roadmap is a sequence, not guaranteed dates.
