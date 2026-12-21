# Component Architecture

**Status:** Draft (Milestone 0)

## Purpose

Responsibilities of each component and their boundaries.

## Components

| Component | Responsibility |
|---|---|
| Intelligence Core | Intent understanding, context, task decomposition, model/tool selection, execution monitoring, recovery, verification |
| Model Gateway | Provider adapters behind one interface; routing, failover, usage/cost/latency tracking, capability registry |
| Agent Runtime | Planner, executor, verifier, scheduler; sequential/parallel/background tasks, persistence, retry, cancellation |
| Memory Services | Working/episodic/semantic/procedural/device/project memory; retrieval; retention controls |
| Security Gateway | Identity, permissions, policy enforcement, approvals, audit logs, emergency stop |
| Device Integration | Tool registry, device communication, execution adapters, synchronisation, offline queues |
| Android Agent | Voice/text UI, supported intents/APIs, local storage, notifications with consent |
| Windows Agent | Local file/app/terminal-adjacent operations within allowlists, system status, browser automation later |

## Boundary rules

- Business logic independent of provider SDKs and UIs.
- Models propose structured tool calls only; trusted gateway validates and executes.
- Each module: defined responsibility, typed interfaces, error handling, logging, unit tests, security checks where applicable, documentation.
- No module is complete because code exists; completion requires tests and verification evidence.

## OPEN DECISION

- Shared contract format between backend and device agents (JSON Schema/OpenAPI generation approach).

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
