# 04 — Intelligence Engine
AEGIS-owned gateway (framework must not own provider choice). Adapters: NVIDIA NIM + Gemini first
(keys Samuel has); OpenAI/Claude/Grok later behind same interface. Streaming, structured tool calls,
capability/latency/cost/privacy-aware routing, health checks, fallback, usage accounting, context
management, redaction before external providers, model evaluation harness. Local models: future.
Fix first: live NVIDIA key on Railway, then Gemini, one by one; prove real reply on A32.
Model Intelligence Benchmarking: golden-task evals (accuracy/latency/reliability/cost) drive
routing; dated reproducible runs only. Context Intelligence Engine assembles provenance-
labelled, token-budgeted project context per task. See `13_ADVANCED_MODULES.md`.
