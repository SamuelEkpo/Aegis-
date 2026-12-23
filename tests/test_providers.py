import os

import httpx
import pytest

from providers import GeminiAdapter, ModelGateway, NvidiaNimAdapter, ProviderError

MSGS = [{"role": "user", "content": "hello"}]


def nvidia_ok(request):
    assert request.headers["authorization"] == "Bearer test-nvidia-key"
    assert request.url.path.endswith("/chat/completions")
    import json
    assert json.loads(request.content)["model"] == "z-ai/glm-5.3-flash"
    return httpx.Response(200, json={
        "model": "z-ai/glm-5.3-flash",
        "choices": [{"message": {"content": "hi from glm"}}]})


def gemini_ok(request):
    assert request.headers["x-goog-api-key"] == "test-gemini-key"
    assert ":generateContent" in str(request.url)
    return httpx.Response(200, json={"candidates": [
        {"content": {"parts": [{"text": "hi "}, {"text": "from gemini"}]}}]})


def test_nvidia_adapter_mocked():
    a = NvidiaNimAdapter(api_key="test-nvidia-key",
                         transport=httpx.MockTransport(nvidia_ok))
    r = a.complete(MSGS)
    assert (r.provider, r.content) == ("nvidia_nim", "hi from glm")


def test_nvidia_payload_low_reasoning_and_token_cap():
    # GLM-5.3-Flash: thinking always on, reasoning_effort defaults to
    # "max" upstream and timed out chat. Payload must pin it low and
    # cap generation (reasoning tokens count toward max_tokens).
    seen = {}

    def handler(request):
        import json
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={
            "model": "z-ai/glm-5.3-flash",
            "choices": [{"message": {"content": "ok"}}]})

    a = NvidiaNimAdapter(api_key="test-nvidia-key",
                         transport=httpx.MockTransport(handler))
    assert a.complete(MSGS).content == "ok"
    assert seen["reasoning_effort"] == "low"
    assert seen["max_tokens"] == 2048


def test_provider_timeout_budget():
    # Regression: 30s scalar timeout killed slow GLM first tokens and
    # opened the circuit breaker. Read budget must be long, connect short.
    from core.config import settings
    assert settings.provider_timeout_seconds >= 120
    a = NvidiaNimAdapter(api_key="test-nvidia-key")
    t = a.http_timeout()
    assert t.read == settings.provider_timeout_seconds
    assert t.connect <= 10
    assert t.write <= 30


def test_gemini_adapter_mocked():
    a = GeminiAdapter(api_key="test-gemini-key",
                      transport=httpx.MockTransport(gemini_ok))
    r = a.complete(MSGS)
    assert (r.provider, r.content) == ("gemini", "hi from gemini")


def test_gemini_default_model_not_deprecated():
    # Regression: gemini-2.5-flash deprecated 1 Dec 2026 and 404s for
    # new API keys (live AEGIS chat, 23 Dec 2026). Default must be the
    # current free-tier model, and the 3.x payload must omit the
    # deprecated temperature sampling parameter.
    seen = {}

    def handler(request):
        import json
        seen["path"] = request.url.path
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"candidates": [
            {"content": {"parts": [{"text": "ok"}]}}]})

    a = GeminiAdapter(api_key="test-gemini-key",
                      transport=httpx.MockTransport(handler))
    assert a.model == "gemini-3.5-flash-lite"
    assert a.complete(MSGS).content == "ok"
    assert "/models/gemini-3.5-flash-lite:generateContent" in seen["path"]
    assert "temperature" not in seen["generationConfig"]


def test_fallback_nvidia_500_to_gemini():
    gw = ModelGateway(adapters=[
        NvidiaNimAdapter(api_key="k", transport=httpx.MockTransport(
            lambda req: httpx.Response(500, json={}))),
        GeminiAdapter(api_key="test-gemini-key",
                      transport=httpx.MockTransport(gemini_ok)),
    ])
    assert gw.complete(MSGS).provider == "gemini"


def test_fallback_on_timeout():
    def boom(req):
        raise httpx.ReadTimeout("slow", request=req)
    gw = ModelGateway(adapters=[
        NvidiaNimAdapter(api_key="k", transport=httpx.MockTransport(boom)),
        GeminiAdapter(api_key="test-gemini-key",
                      transport=httpx.MockTransport(gemini_ok)),
    ])
    assert gw.complete(MSGS).content == "hi from gemini"


def test_unconfigured_and_unknown_provider():
    gw = ModelGateway(adapters=[NvidiaNimAdapter(api_key=""),
                                GeminiAdapter(api_key="")])
    assert not gw.any_configured
    assert [s.status for s in gw.statuses()] == ["unconfigured"] * 2
    with pytest.raises(ProviderError):
        gw.complete(MSGS)
    with pytest.raises(ProviderError):
        gw.complete(MSGS, preferred="bogus")


def test_providers_endpoint_no_secrets(client, regular_user_token):
    r = client.get("/api/v1/assistant/providers",
                   headers={"Authorization": f"Bearer {regular_user_token}"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert {p["provider"] for p in body} == {"nvidia_nim", "gemini"}
    assert all("key" not in str(p).lower() or "configured" in p for p in body)


@pytest.mark.skipif(
    not (os.getenv("NVIDIA_NIM_API_KEY") or os.getenv("GEMINI_API_KEY")),
    reason="no provider keys in env; live test skipped")
def test_live_provider():
    r = ModelGateway().complete([{"role": "user", "content": "Reply: ok"}])
    assert r.content


def test_gemini_is_default_provider():
    # Regression: NVIDIA GLM timed out repeatedly live (180s, 23 Dec
    # 2026) while Gemini replied in ~1s. Default routing must try
    # Gemini first; NVIDIA stays as fallback.
    from core.config import settings
    assert settings.default_model_provider == "gemini"
    gw = ModelGateway(adapters=[
        NvidiaNimAdapter(api_key=""),
        GeminiAdapter(api_key="")])
    assert gw.default_provider == "gemini"
    assert gw._ordered()[0].name == "gemini"
