# AI Provider Architecture

**Status:** Draft (Milestone 0)

## Purpose

Multi-model gateway: provider abstraction, routing, failover, cost/privacy awareness.

## Provider order (amended for Samuel's resources)

1. NVIDIA NIM — GLM-5.3-Flash (free tier, key already in use)
2. Google Gemini (existing Google key route)
3. Later: OpenAI, Anthropic Claude, xAI Grok — adapters behind the same interface when keys/budget exist

AEGIS is initially an agent powered by existing models, not a newly trained foundation model. A fine-tuned own model is a later R&D question.

## Common provider interface

Every adapter implements `generate(messages, **kwargs)`, `health_check()`, `get_usage()` (async), and normalises responses, token usage, errors, timeouts, tool calls, capabilities, and streaming events. Official provider SDKs/HTTP APIs sit behind this internal interface; business logic never depends on a vendor SDK directly.

## Routing logic

Consider task type, model capability, context-window needs, availability, latency, cost, privacy requirements, and user preference. Provider failure triggers controlled fallback only where the alternate supports the task; never silently downgrade privacy requirements or tool permissions. Track token usage, cost, latency, and availability per provider.

## Rules

Never hard-code API keys or configurable model IDs. Secrets from environment/secrets manager only, never logged. Redact sensitive data before external calls.

## OPEN DECISION

- Default routing table per task type once both first providers are live and measured.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
