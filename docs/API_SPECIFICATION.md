# API Specification

**Status:** Draft (Milestone 0)

## Purpose

Versioned API contracts under /api/v1; typed requests/responses, idempotency for retried actions.

## Endpoints (planned)

| Endpoint | Responsibility |
|---|---|
| POST /api/v1/auth/register | Create account |
| POST /api/v1/auth/login | Authenticate, issue tokens |
| POST /api/v1/devices/register | Register device, issue device credential |
| POST /api/v1/devices/pair | Pair phone and laptop (authenticated, time-limited, revocable) |
| GET /api/v1/devices | List connected devices |
| POST /api/v1/assistant/chat | Conversation turn |
| POST /api/v1/assistant/voice | Voice processing |
| POST /api/v1/agent/tasks | Submit agent task |
| GET /api/v1/agent/tasks/{id} | Task status/progress |
| POST /api/v1/agent/tasks/{id}/cancel | Cancel task |
| GET/POST /api/v1/memory | Retrieve/store authorised memories |
| GET /api/v1/models | Available model capabilities |
| GET /api/v1/audit | Authorised audit history |

WebSocket channels (planned): live conversation, task execution updates, device presence, notifications, cross-device events.

## Contract rules

- Actual model identifier comes from provider configuration, never hard-coded assumptions.
- Generic auth errors; no email enumeration.
- Explicit task state transitions validated server-side.
- Idempotency keys for retried actions.

Example chat request: `{"conversation_id": null, "message": "Hello Aegis", "device_id": null}` → response includes conversation_id, message, provider, model, status.

## OPEN DECISION

- Streaming response format (SSE vs WebSocket) for chat.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
