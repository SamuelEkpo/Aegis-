# AEGIS Master Specification

**Status:** Draft (Milestone 0)

## Purpose

The governing product specification: what AEGIS is, who it serves, and the principles every later document must obey.

## Product definition

AEGIS (Autonomous Executive & General Intelligence System) is a cross-platform personal AI assistant and autonomous agent operating across Android smartphones and Windows computers. It understands natural language (voice and text), reasons through tasks, controls permitted device functions, and executes approved categories of work — offline where practical, online for heavier reasoning.

## Core design principles

1. Model independence — no single vendor lock-in; providers are replaceable.
2. Device independence — core works if one device is offline; local operations continue where possible.
3. Secure execution — reasoning, requesting an action, executing it, and verifying it are separate steps.
4. Persistent, controllable memory — user can inspect, export, and delete.
5. Local-first operations where practical; cloud-assisted intelligence.
6. Observable, verifiable task execution — success requires evidence, not model assertion.
7. Extensible integration architecture.
8. Reliability, privacy, security, transparency, and user control over apparent autonomy.

## Finalised product decisions

| Dimension | Decision |
|---|---|
| Identity | Voice assistant + autonomous AI agent, name AEGIS |
| Activation | Manual button first; custom wake word ("Hey Aegis") later |
| Autonomy | Fully autonomous within defined security boundaries; approval for sensitive actions |
| Intelligence | Multi-model gateway; first NVIDIA NIM GLM-5.3-Flash + Gemini |
| Mobile | Android (Kotlin/Jetpack Compose), Galaxy A32 first target |
| Desktop | Windows-first (Tauri/React + local Python agent), extensible |
| Execution | Hybrid local + cloud, explicit offline tier |
| Sync | Real-time target, offline queues |
| Memory | Persistent, user-controlled |
| Interaction | Voice, text, visual, contextual |

## Example commands (planned)

"Open my laptop development environment and inspect my projects." "Find important emails I haven't responded to." "Research this technology and prepare a report." "Turn on my hotspot." "Monitor my project and alert me when something breaks." "Create a reminder for tomorrow." "Explain what's happening on my screen." "Find a solution to this programming error and implement it."

## Autonomy principle

Fully autonomous does not mean unrestricted. Routine operations may run independently; financial transactions, destructive operations, security-sensitive changes, and actions involving other people require explicit authorisation. See `TOOL_PERMISSION_MODEL.md`.

## OPEN DECISION

- Samuel's first five daily tasks (to anchor Sprint 01+ scope toward real use).
- Trademark/domain check for "Aegis" before any public launch.
- Whether AEGIS remains personal-only or becomes a Sterling product.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
