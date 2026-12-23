# 16 — Phase 2 Intelligence Gateway (implemented on `aegis-v2`, 23 Dec 2026)

Samuel: "Continue the project update" after Phase 1. Web/phone only; no Windows.
`main` (live v0.4.0) untouched; nothing here is deployed yet.

## Implemented
- **Streaming** (`ModelGateway.stream`, NVIDIA + Gemini SSE parsing):
  fallback to the next provider only if the first fails *before* its first
  chunk — replies are never spliced. `POST /api/v1/assistant/chat/stream`
  emits SSE `delta`/`tool_call`/`done`/`stored`/`error`; persistence after
  completion; mid-stream failure stores only the user message, no partial
  assistant reply saved as complete. PWA consumes it token-by-token with
  fallback to non-streaming `chat()` only when nothing was received.
- **Structured tool calls**: validated tool declarations, NVIDIA
  `tool_calls` + Gemini `functionCall` parsed into `ToolCall` proposals.
  The gateway/chat path **never executes** them; execution remains policy
  engine + approval flow (Phase 1). Chat response surfaces `tool_calls`.
- **Capability registry + routing**: per-adapter streaming/tool-call/
  context-window capabilities; requirement-aware fallback filtering
  (`min_context_tokens`, tool calls, streaming); health-aware ordering
  (latency EMA), circuit breaker (threshold/cooldown env-configurable,
  default/default-provider still probed half-open). `GET /providers` now
  reports capabilities, health, consecutive failures, avg latency.
- **Usage accounting**: `provider_usage` table + migration
  `20261223_phase2_gateway`; one row per call (provider/model/tokens/
  latency/streamed, cost only when rates configured — unknown stays
  null, never invented). `GET /providers/usage` owner-scoped totals.
- **Redaction + context budget**: pattern-based secret redaction
  (`core/redact.py`: provider keys, bearer/JWT/PEM, key=value secrets) on
  every outbound copy; stored conversation keeps original text. Context
  trimmed to `PROVIDER_MAX_CONTEXT_CHARS`, keeping system + latest turns.
- **Benchmark harness** (`providers/benchmark.py`): golden tasks with
  deterministic scorers, dated reproducible report (accuracy/latency/
  tokens). Explicit invocation only; never scheduled, never in tests
  against live providers.
- Process-wide gateway singleton so health/circuit state survives requests.

## Evidence
- Baseline reproduced before changes: backend 47 passed, 1 skipped.
- After Phase 2: **backend 60 passed, 1 skipped** (13 new tests in
  `tests/test_phase2_gateway.py`: both providers' streaming, pre-chunk
  fallback, tool-call proposals both providers, invalid tool rejection,
  redaction/context budget, circuit breaker + recovery, context routing,
  benchmark harness incl. secret-not-sent, providers/usage endpoints,
  SSE stored-only + delta/persistence/usage).
- Frontend: 12/12 node tests, typecheck pass, production build pass.

## Not done / honest limits
- **Live provider reply still unproven**: Railway NVIDIA key value not
  detected (Samuel re-paste pending); Gemini key not set up yet. All
  Phase 2 provider behaviour is mock-transport proven only.
- OpenAI/Claude/Grok adapters not built (no keys); interface ready.
- Cost = null until Samuel sets per-1k rates in env.
- Postgres migration unexercised (SQLite tests only); CI workflow still
  unpushed (connector lacks Workflows permission — Samuel pushes it).
- No deploy, no A32 test of streaming; branch only.
- Phase 3 (agent runtime) not started; Samuel approves phase transitions.
