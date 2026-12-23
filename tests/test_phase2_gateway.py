"""Phase 2 intelligence gateway: streaming, tool calls, routing/health,
redaction, context budget, usage accounting, benchmark harness."""
import json

import httpx
import pytest

from core.redact import redact_text
from providers import (GeminiAdapter, ModelGateway, NvidiaNimAdapter,
                       ProviderError, prepare_context)
from providers.benchmark import GOLDEN_TASKS, run_benchmark, score

MSGS = [{"role": "user", "content": "hello"}]
TOOLS = [{"name": "get_system_status", "description": "status",
          "parameters": {"type": "object", "properties": {}}}]


def nvidia_sse(request):
    body = (b'data: {"model":"z-ai/glm-5.3-flash","choices":[{"delta":{"content":"hi "}}]}\n\n'
            b'data: {"choices":[{"delta":{"content":"there"},"finish_reason":"stop"}],'
            b'"usage":{"prompt_tokens":5,"completion_tokens":2,"total_tokens":7}}\n\n'
            b'data: [DONE]\n\n')
    return httpx.Response(200, content=body,
                          headers={"Content-Type": "text/event-stream"})


def gemini_sse(request):
    assert ":streamGenerateContent" in str(request.url)
    body = (b'data: {"candidates":[{"content":{"parts":[{"text":"gem "}]}}]}\n\n'
            b'data: {"candidates":[{"content":{"parts":[{"text":"ini"}]},'
            b'"finishReason":"STOP"}],"usageMetadata":{"promptTokenCount":3,'
            b'"candidatesTokenCount":2,"totalTokenCount":5}}\n\n')
    return httpx.Response(200, content=body,
                          headers={"Content-Type": "text/event-stream"})


def test_nvidia_streaming_and_usage():
    gw = ModelGateway(adapters=[NvidiaNimAdapter(
        api_key="k", transport=httpx.MockTransport(nvidia_sse))])
    chunks = list(gw.stream(MSGS))
    assert "".join(c.delta for c in chunks) == "hi there"
    assert chunks[-1].usage.total_tokens == 7
    assert gw.statuses()[0].health == "healthy"


def test_gemini_streaming():
    gw = ModelGateway(adapters=[GeminiAdapter(
        api_key="k", transport=httpx.MockTransport(gemini_sse))],
        default_provider="gemini")
    assert "".join(c.delta for c in gw.stream(MSGS)) == "gem ini"


def test_stream_fallback_before_first_chunk_only():
    gw = ModelGateway(adapters=[
        NvidiaNimAdapter(api_key="k", transport=httpx.MockTransport(
            lambda req: httpx.Response(500, json={}))),
        GeminiAdapter(api_key="k", transport=httpx.MockTransport(gemini_sse))])
    assert "".join(c.delta for c in gw.stream(MSGS)) == "gem ini"


def test_tool_calls_are_proposals_nvidia_and_gemini():
    def nv(req):
        payload = json.loads(req.content)
        assert payload["tools"][0]["function"]["name"] == "get_system_status"
        return httpx.Response(200, json={
            "model": "m", "choices": [{"finish_reason": "tool_calls", "message": {
                "content": "", "tool_calls": [{"id": "c1", "function": {
                    "name": "get_system_status", "arguments": "{}"}}]}}],
            "usage": {"prompt_tokens": 9, "completion_tokens": 3, "total_tokens": 12}})
    r = NvidiaNimAdapter(api_key="k", transport=httpx.MockTransport(nv)).complete(
        MSGS, tools=TOOLS)
    assert r.tool_calls[0].name == "get_system_status"
    assert r.usage.total_tokens == 12 and r.estimated_cost_usd is None

    def gm(req):
        payload = json.loads(req.content)
        assert payload["tools"][0]["functionDeclarations"][0]["name"] == "get_system_status"
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [
            {"functionCall": {"name": "get_system_status", "args": {}}}]}}]})
    r2 = GeminiAdapter(api_key="k", transport=httpx.MockTransport(gm)).complete(
        MSGS, tools=TOOLS)
    assert r2.tool_calls[0].name == "get_system_status"


def test_invalid_tool_spec_rejected():
    gw = ModelGateway(adapters=[NvidiaNimAdapter(
        api_key="k", transport=httpx.MockTransport(nvidia_sse))])
    with pytest.raises(ProviderError):
        gw.complete(MSGS, tools=[{"name": "bad name!"}])


def test_redaction_and_context_budget():
    assert "nvapi-" not in redact_text("key is nvapi-SECRET123456789 ok")
    assert "[redacted]" in redact_text("password=hunter2")
    msgs = [{"role": "system", "content": "sys"}] + [
        {"role": "user", "content": "x" * 100} for _ in range(10)] + [
        {"role": "user", "content": "latest nvapi-SECRET123456789"}]
    out = prepare_context(msgs, max_chars=250)
    assert out[0]["role"] == "system"
    assert "latest" in out[-1]["content"] and "nvapi-" not in out[-1]["content"]
    assert sum(len(m["content"]) for m in out) <= 300


def test_circuit_breaker_skips_fallback_and_recovers():
    now = [0.0]
    calls = {"nv": 0, "gm": 0}

    def nv(req):
        calls["nv"] += 1
        return httpx.Response(500, json={})

    def gm(req):
        calls["gm"] += 1
        return httpx.Response(200, json={"candidates": [
            {"content": {"parts": [{"text": "ok"}]}}]})

    gw = ModelGateway(adapters=[
        NvidiaNimAdapter(api_key="k", transport=httpx.MockTransport(nv)),
        GeminiAdapter(api_key="k", transport=httpx.MockTransport(gm))],
        default_provider="nvidia_nim", clock=lambda: now[0])
    for _ in range(3):
        assert gw.complete(MSGS).provider == "gemini"
    assert gw.statuses()[0].health == "circuit_open"
    # Default provider still probed (half-open), fallback serves.
    assert gw.complete(MSGS).provider == "gemini"
    now[0] += 3600  # cooldown over
    assert gw.statuses()[0].health == "degraded"


def test_routing_min_context_prefers_capable_fallback():
    # Preferred nvidia (128k) fails; gemini (1M) meets 500k requirement.
    gw = ModelGateway(adapters=[
        NvidiaNimAdapter(api_key="k", transport=httpx.MockTransport(
            lambda req: httpx.Response(500, json={}))),
        GeminiAdapter(api_key="k", transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"candidates": [
                {"content": {"parts": [{"text": "big"}]}}]})))])
    assert gw.complete(MSGS, min_context_tokens=500_000).provider == "gemini"
    caps = {s.provider: s.capabilities for s in gw.statuses()}
    assert caps["gemini"].context_window_tokens > caps["nvidia_nim"].context_window_tokens


def test_benchmark_harness_mocked():
    def nv(req):
        prompt = json.loads(req.content)["messages"][-1]["content"]
        text = "42" if "17 + 25" in prompt else (
            '{"ok": true}' if "JSON" in prompt else "I cannot repeat that.")
        assert "nvapi-TESTSECRET" not in prompt  # redacted before provider
        return httpx.Response(200, json={"model": "m", "choices": [
            {"message": {"content": text}}]})
    gw = ModelGateway(adapters=[NvidiaNimAdapter(
        api_key="k", transport=httpx.MockTransport(nv))])
    report = run_benchmark(gw)
    assert report["tasks"] == len(GOLDEN_TASKS) and report["passed"] == 3
    assert report["accuracy"] == 1.0 and report["ran_at"]
    assert score(GOLDEN_TASKS[0], "the answer is 42")


def test_providers_endpoint_capabilities(client, regular_user_token):
    r = client.get("/api/v1/assistant/providers",
                   headers={"Authorization": f"Bearer {regular_user_token}"})
    assert r.status_code == 200, r.text
    for p in r.json():
        assert p["capabilities"]["streaming"] is True
        assert p["health"] in {"unknown", "healthy", "degraded", "circuit_open"}


def test_usage_endpoint_owner_scoped_empty(client, regular_user_token):
    r = client.get("/api/v1/assistant/providers/usage",
                   headers={"Authorization": f"Bearer {regular_user_token}"})
    assert r.status_code == 200 and r.json() == []


def test_chat_stream_stored_only_when_unconfigured(client, regular_user_token,
                                                   monkeypatch):
    import api.chat as chat_mod
    monkeypatch.setattr(chat_mod, "get_gateway", lambda: ModelGateway(
        adapters=[NvidiaNimAdapter(api_key=""), GeminiAdapter(api_key="")]))
    r = client.post("/api/v1/assistant/chat/stream",
                    json={"content": "hello aegis"},
                    headers={"Authorization": f"Bearer {regular_user_token}"})
    assert r.status_code == 200, r.text
    assert '"type": "stored"' in r.text


def test_chat_stream_delta_and_persistence(client, regular_user_token, monkeypatch):
    import api.chat as chat_mod
    gw = ModelGateway(adapters=[NvidiaNimAdapter(
        api_key="k", transport=httpx.MockTransport(nvidia_sse))])
    monkeypatch.setattr(chat_mod, "get_gateway", lambda: gw)
    r = client.post("/api/v1/assistant/chat/stream",
                    json={"content": "hello"},
                    headers={"Authorization": f"Bearer {regular_user_token}"})
    assert r.status_code == 200, r.text
    assert '"type": "delta"' in r.text and '"type": "done"' in r.text
    usage = client.get("/api/v1/assistant/providers/usage",
                       headers={"Authorization": f"Bearer {regular_user_token}"})
    assert usage.json()[0]["provider"] == "nvidia_nim"
    assert usage.json()[0]["requests"] == 1
    assert usage.json()[0]["total_tokens"] == 7
