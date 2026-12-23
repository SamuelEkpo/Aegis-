"""AEGIS-owned model gateway (Phase 2 intelligence gateway).

Providers: NVIDIA NIM + Gemini today; OpenAI/Claude/Grok join behind the
same adapter interface when Samuel has keys (config already reserves them).
The orchestration framework never owns provider choice — this module does.

Phase 2 adds: streaming (SSE, fallback only before first chunk), structured
tool calls (proposals only; gateway NEVER executes tools — execution stays
with policy/approvals), capability registry + requirement/health-aware
routing with circuit breaker, usage accounting, secret redaction and
context budgeting on outbound requests.

Keys from environment via core.config.Settings only. Never log keys.
Adapters accept an httpx transport for mocked tests.
"""
import json
import threading
import time
from dataclasses import dataclass
from typing import Iterable, Iterator, Optional

import httpx

from core.config import settings
from core.redact import redact_messages


class ProviderError(Exception):
    """Generic provider failure; message never contains secrets."""


@dataclass(frozen=True)
class ToolCall:
    """A model-proposed tool call. A proposal, never an execution."""
    id: str
    name: str
    arguments: dict


@dataclass(frozen=True)
class Usage:
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None


@dataclass(frozen=True)
class ChatResult:
    provider: str
    model: str
    content: str
    tool_calls: tuple = ()
    usage: Usage = Usage()
    latency_ms: Optional[int] = None
    finish_reason: Optional[str] = None
    estimated_cost_usd: Optional[float] = None


@dataclass(frozen=True)
class StreamChunk:
    provider: str
    model: str
    delta: str = ""
    tool_calls: tuple = ()
    usage: Usage = Usage()
    finish_reason: Optional[str] = None


@dataclass(frozen=True)
class Capabilities:
    streaming: bool = True
    tool_calls: bool = True
    context_window_tokens: int = 128_000


@dataclass(frozen=True)
class ProviderStatus:
    provider: str
    model: str
    configured: bool
    status: str
    capabilities: Capabilities = Capabilities()
    health: str = "unknown"
    consecutive_failures: int = 0
    avg_latency_ms: Optional[int] = None


def estimate_tokens(text: str) -> int:
    return max(1, len(text or "") // 4)


def _clean(messages: Iterable[dict]) -> list[dict]:
    out = []
    for m in messages:
        role = m.get("role") or "user"
        if role not in ("system", "user", "assistant"):
            raise ProviderError(f"invalid message role: {role}")
        if not isinstance(m.get("content"), (str, type(None))):
            raise ProviderError("message content must be text")
        content = (m.get("content") or "").strip()
        if content:
            out.append({"role": role, "content": content})
    if not out:
        raise ProviderError("no messages to send")
    return out


def prepare_context(messages, max_chars=None):
    """Redact secrets + budget: keep system + most recent turns that fit;
    the current (final) message is always kept."""
    msgs = redact_messages(_clean(messages))
    budget = max_chars or settings.provider_max_context_chars
    if sum(len(m["content"]) for m in msgs) <= budget:
        return msgs
    system = [m for m in msgs if m["role"] == "system"]
    rest = [m for m in msgs if m["role"] != "system"]
    used = sum(len(m["content"]) for m in system)
    kept = []
    for m in reversed(rest):
        if kept and used + len(m["content"]) > budget:
            break
        kept.append(m)
        used += len(m["content"])
    out = system + list(reversed(kept))
    total = sum(len(m["content"]) for m in out)
    marker = " […context trimmed…]"
    while total > budget:  # hard cap: trim longest message, visibly
        longest = max(out, key=lambda m: len(m["content"]))
        if len(longest["content"]) <= len(marker):
            break
        excess = total - budget + len(marker)
        longest["content"] = longest["content"][:max(0, len(longest["content"]) - excess)] + marker
        total = sum(len(m["content"]) for m in out)
    return out


def _validate_tools(tools):
    if not tools:
        return []
    out = []
    for t in tools:
        if not isinstance(t, dict):
            raise ProviderError("invalid tool specification")
        fn = t.get("function") if t.get("type") == "function" else t
        name = (fn or {}).get("name") or ""
        if not name or not all(c.isalnum() or c in "_-" for c in name):
            raise ProviderError("invalid tool name")
        params = (fn or {}).get("parameters") or {"type": "object", "properties": {}}
        if not isinstance(params, dict) or params.get("type", "object") != "object":
            raise ProviderError("invalid tool parameters")
        if any(o["name"] == name for o in out):
            raise ProviderError(f"duplicate tool name: {name}")
        out.append({"name": name, "description": (fn or {}).get("description") or "",
                    "parameters": params})
    return out


def _cost(usage, rate_in, rate_out):
    if usage.prompt_tokens is None and usage.completion_tokens is None:
        return None
    if not rate_in and not rate_out:
        return None  # rates unconfigured: cost unknown, never invented
    return round(((usage.prompt_tokens or 0) * (rate_in or 0)
                  + (usage.completion_tokens or 0) * (rate_out or 0)) / 1000, 6)


class _BaseAdapter:
    name = "base"
    capabilities = Capabilities()

    def __init__(self, api_key, model, base_url, timeout, transport,
                 rate_in=0.0, rate_out=0.0):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.transport = transport
        self.rate_in = rate_in
        self.rate_out = rate_out

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def http_timeout(self) -> httpx.Timeout:
        """Long read budget (slow first token / generation), short
        connect/write/pool so dead endpoints still fail fast."""
        return httpx.Timeout(connect=min(10.0, self.timeout),
                             read=self.timeout,
                             write=min(30.0, self.timeout),
                             pool=min(10.0, self.timeout))

    def status(self, health="unknown", failures=0, avg_latency_ms=None):
        return ProviderStatus(self.name, self.model, self.configured,
                              "configured" if self.configured else "unconfigured",
                              self.capabilities, health, failures, avg_latency_ms)


class NvidiaNimAdapter(_BaseAdapter):
    name = "nvidia_nim"
    capabilities = Capabilities(True, True, 128_000)

    def __init__(self, api_key=None, model=None, base_url=None, timeout=None,
                 transport=None):
        super().__init__(
            settings.nvidia_nim_api_key if api_key is None else api_key,
            model or settings.nvidia_nim_model or "z-ai/glm-5.3-flash",
            base_url or settings.nvidia_nim_base_url,
            timeout or settings.provider_timeout_seconds, transport,
            settings.nvidia_cost_per_1k_input_usd,
            settings.nvidia_cost_per_1k_output_usd)

    def _payload(self, messages, tools, stream, temperature, max_tokens):
        payload = {"model": self.model, "messages": prepare_context(messages),
                   "temperature": temperature, "stream": stream,
                   # Reasoning tokens count toward this cap on GLM.
                   "max_tokens": max_tokens or settings.provider_max_tokens}
        # GLM-5.3-Flash thinking is always on and reasoning_effort
        # defaults to "max" upstream, which timed out ordinary chat at
        # the old 30s budget. Default "low" (config); omit when blank.
        effort = (settings.nvidia_reasoning_effort or "").strip().lower()
        if effort:
            payload["reasoning_effort"] = effort
        specs = _validate_tools(tools)
        if specs:
            payload["tools"] = [{"type": "function", "function": s} for s in specs]
            payload["tool_choice"] = "auto"
        return payload

    def _headers(self):
        return {"Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"}

    def complete(self, messages, tools=None, temperature=0.7, max_tokens=None):
        if not self.configured:
            raise ProviderError("nvidia_nim not configured")
        started = time.monotonic()
        try:
            with httpx.Client(timeout=self.http_timeout(), transport=self.transport) as c:
                r = c.post(f"{self.base_url}/chat/completions", headers=self._headers(),
                           json=self._payload(messages, tools, False, temperature, max_tokens))
                r.raise_for_status()
                data = r.json()
        except httpx.TimeoutException:
            raise ProviderError("nvidia_nim timed out") from None
        except httpx.HTTPError as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            raise ProviderError(f"nvidia_nim request failed ({code or 'network'})") from None
        try:
            choice = data["choices"][0]
            msg = choice["message"]
            content = (msg.get("content") or "").strip()
            calls = []
            for tc in msg.get("tool_calls") or []:
                fn = tc.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except (ValueError, TypeError):
                    raise ProviderError("nvidia_nim returned malformed tool arguments") from None
                if not isinstance(args, dict) or not fn.get("name"):
                    raise ProviderError("nvidia_nim returned malformed tool call")
                calls.append(ToolCall(tc.get("id") or "", fn.get("name") or "", args))
        except (KeyError, IndexError, AttributeError, TypeError):
            raise ProviderError("nvidia_nim returned no content") from None
        if not content and not calls:
            raise ProviderError("nvidia_nim returned empty content")
        u = data.get("usage") or {}
        usage = Usage(u.get("prompt_tokens"), u.get("completion_tokens"), u.get("total_tokens"))
        return ChatResult(self.name, data.get("model") or self.model, content,
                          tuple(calls), usage, int((time.monotonic() - started) * 1000),
                          choice.get("finish_reason"), _cost(usage, self.rate_in, self.rate_out))

    def stream(self, messages, tools=None, temperature=0.7, max_tokens=None):
        if not self.configured:
            raise ProviderError("nvidia_nim not configured")
        try:
            with httpx.Client(timeout=self.http_timeout(), transport=self.transport) as c:
                with c.stream("POST", f"{self.base_url}/chat/completions",
                              headers=self._headers(),
                              json=self._payload(messages, tools, True, temperature, max_tokens)) as r:
                    r.raise_for_status()
                    pending = {}  # index -> [id, name, args_text]
                    for line in r.iter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            obj = json.loads(data)
                            choice = (obj.get("choices") or [{}])[0]
                            d = choice.get("delta") or {}
                            delta = d.get("content") or ""
                            for tc in d.get("tool_calls") or []:
                                slot = pending.setdefault(tc.get("index", 0), ["", "", ""])
                                if tc.get("id"): slot[0] = tc["id"]
                                fn = tc.get("function") or {}
                                if fn.get("name"): slot[1] = fn["name"]
                                if fn.get("arguments"): slot[2] += fn["arguments"]
                            u = obj.get("usage") or {}
                            calls = ()
                            if choice.get("finish_reason") and pending:
                                built = []
                                for _i, (cid, cname, cargs) in sorted(pending.items()):
                                    try: parsed = json.loads(cargs or "{}")
                                    except ValueError:
                                        raise ProviderError("nvidia_nim returned malformed tool arguments") from None
                                    if not isinstance(parsed, dict) or not cname:
                                        raise ProviderError("nvidia_nim returned malformed tool call")
                                    built.append(ToolCall(cid, cname, parsed))
                                calls = tuple(built); pending = {}
                            yield StreamChunk(self.name, obj.get("model") or self.model, delta, calls,
                                              Usage(u.get("prompt_tokens"), u.get("completion_tokens"),
                                                    u.get("total_tokens")),
                                              choice.get("finish_reason"))
                        except ProviderError:
                            raise
                        except (ValueError, AttributeError, TypeError):
                            raise ProviderError("nvidia_nim returned malformed stream chunk") from None
        except httpx.TimeoutException:
            raise ProviderError("nvidia_nim timed out") from None
        except httpx.HTTPError as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            raise ProviderError(f"nvidia_nim request failed ({code or 'network'})") from None


class GeminiAdapter(_BaseAdapter):
    name = "gemini"
    capabilities = Capabilities(True, True, 1_000_000)

    def __init__(self, api_key=None, model=None, base_url=None, timeout=None,
                 transport=None):
        super().__init__(
            settings.gemini_api_key if api_key is None else api_key,
            model or settings.gemini_model or "gemini-3.5-flash-lite",
            base_url or settings.gemini_base_url,
            timeout or settings.provider_timeout_seconds, transport,
            settings.gemini_cost_per_1k_input_usd,
            settings.gemini_cost_per_1k_output_usd)

    def _payload(self, messages, tools, temperature, max_tokens):
        contents, system = [], []
        for m in prepare_context(messages):
            if m["role"] == "system":
                system.append(m["content"])
            else:
                contents.append({"role": "model" if m["role"] == "assistant" else "user",
                                 "parts": [{"text": m["content"]}]})
        if not contents:
            raise ProviderError("no messages to send")
        # Gemini 3.x deprecates sampling params (temperature ignored,
        # future 400); omit it. temperature arg kept for gateway parity.
        payload = {"contents": contents, "generationConfig": {
            "maxOutputTokens": max_tokens or settings.provider_max_tokens}}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": "\n".join(system)}]}
        specs = _validate_tools(tools)
        if specs:
            payload["tools"] = [{"functionDeclarations": specs}]
        return payload

    def _headers(self):
        return {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}

    @staticmethod
    def _parse(data, strip=True):
        cand = data["candidates"][0]
        parts = cand["content"]["parts"]
        content = "".join(p.get("text", "") for p in parts)
        if strip:
            content = content.strip()
        calls = []
        for p in parts:
            fc = p.get("functionCall")
            if fc:
                args = fc.get("args") or {}
                if not isinstance(args, dict) or not fc.get("name"):
                    raise ProviderError("gemini returned malformed tool call")
                calls.append(ToolCall(fc.get("id") or "", fc.get("name") or "", args))
        u = data.get("usageMetadata") or {}
        usage = Usage(u.get("promptTokenCount"), u.get("candidatesTokenCount"),
                      u.get("totalTokenCount"))
        return content, tuple(calls), usage, cand.get("finishReason")

    def complete(self, messages, tools=None, temperature=0.7, max_tokens=None):
        if not self.configured:
            raise ProviderError("gemini not configured")
        started = time.monotonic()
        try:
            with httpx.Client(timeout=self.http_timeout(), transport=self.transport) as c:
                r = c.post(f"{self.base_url}/models/{self.model}:generateContent",
                           headers=self._headers(),
                           json=self._payload(messages, tools, temperature, max_tokens))
                r.raise_for_status()
                data = r.json()
        except httpx.TimeoutException:
            raise ProviderError("gemini timed out") from None
        except httpx.HTTPError as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            raise ProviderError(f"gemini request failed ({code or 'network'})") from None
        try:
            content, calls, usage, finish = self._parse(data)
        except (KeyError, IndexError, AttributeError, TypeError):
            raise ProviderError("gemini returned no content") from None
        if not content and not calls:
            raise ProviderError("gemini returned empty content")
        return ChatResult(self.name, self.model, content, calls, usage,
                          int((time.monotonic() - started) * 1000), finish,
                          _cost(usage, self.rate_in, self.rate_out))

    def stream(self, messages, tools=None, temperature=0.7, max_tokens=None):
        if not self.configured:
            raise ProviderError("gemini not configured")
        try:
            with httpx.Client(timeout=self.http_timeout(), transport=self.transport) as c:
                with c.stream("POST",
                              f"{self.base_url}/models/{self.model}:streamGenerateContent?alt=sse",
                              headers=self._headers(),
                              json=self._payload(messages, tools, temperature, max_tokens)) as r:
                    r.raise_for_status()
                    for line in r.iter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            content, calls, usage, finish = self._parse(json.loads(data), strip=False)
                        except ProviderError:
                            raise
                        except Exception:
                            raise ProviderError("gemini returned malformed stream chunk") from None
                        yield StreamChunk(self.name, self.model, content, calls, usage, finish)
        except httpx.TimeoutException:
            raise ProviderError("gemini timed out") from None
        except httpx.HTTPError as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            raise ProviderError(f"gemini request failed ({code or 'network'})") from None


@dataclass
class _Health:
    consecutive_failures: int = 0
    successes: int = 0
    latency_ema_ms: Optional[float] = None
    circuit_open_until: float = 0.0


class ModelGateway:
    """Capability/health-aware routing. Explicit preference first; else
    default, then requirement-meeting fallbacks, circuit-open last,
    fastest observed latency first."""

    def __init__(self, adapters=None, default_provider=None, clock=None):
        self.adapters = adapters or [NvidiaNimAdapter(), GeminiAdapter()]
        self.default_provider = (
            default_provider or settings.default_model_provider or "nvidia_nim").lower()
        self._health = {a.name: _Health() for a in self.adapters}
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()

    def _circuit_open(self, name):
        return self._clock() < self._health[name].circuit_open_until

    def _record_success(self, name, latency_ms):
        with self._lock:
            return self._record_success_locked(name, latency_ms)
    def _record_success_locked(self, name, latency_ms):
        h = self._health[name]
        h.consecutive_failures = 0
        h.successes += 1
        h.circuit_open_until = 0.0
        if latency_ms is not None:
            h.latency_ema_ms = (latency_ms if h.latency_ema_ms is None
                                else 0.7 * h.latency_ema_ms + 0.3 * latency_ms)

    def _record_failure(self, name):
        with self._lock:
            return self._record_failure_locked(name)
    def _record_failure_locked(self, name):
        h = self._health[name]
        h.consecutive_failures += 1
        if h.consecutive_failures >= settings.provider_circuit_failure_threshold:
            h.circuit_open_until = self._clock() + settings.provider_circuit_cooldown_seconds

    def statuses(self):
        out = []
        for a in self.adapters:
            h = self._health[a.name]
            if not a.configured:
                health = "unknown"
            elif self._circuit_open(a.name):
                health = "circuit_open"
            elif h.consecutive_failures:
                health = "degraded"
            elif h.successes:
                health = "healthy"
            else:
                health = "unknown"
            out.append(a.status(health, h.consecutive_failures,
                                int(h.latency_ema_ms) if h.latency_ema_ms else None))
        return out

    @property
    def any_configured(self):
        return any(a.configured for a in self.adapters)

    def _ordered(self, preferred=None, require_streaming=False,
                 require_tool_calls=False, min_context_tokens=0):
        aliases = {"nvidia": "nvidia_nim", "nim": "nvidia_nim", "google": "gemini"}
        raw = (preferred or self.default_provider or "").lower()
        want = aliases.get(raw, raw)
        first = [a for a in self.adapters if a.name == want]
        rest = [a for a in self.adapters if a.name != want]
        if preferred and not first:
            raise ProviderError(f"unknown provider: {preferred}")

        def meets(a):
            c = a.capabilities
            return ((not require_streaming or c.streaming)
                    and (not require_tool_calls or c.tool_calls)
                    and c.context_window_tokens >= min_context_tokens)

        if preferred and first and not meets(first[0]):
            raise ProviderError(f"{want} does not meet requested capabilities")
        first = [a for a in first if meets(a)]
        rest = [a for a in rest if meets(a)]
        rest.sort(key=lambda a: (
            self._circuit_open(a.name),
            self._health[a.name].latency_ema_ms
            if self._health[a.name].latency_ema_ms is not None else float("inf")))
        return first + rest

    def _skip_circuit(self, adapter, preferred):
        # Open circuit skips every provider incl. default (audit fix: the
        # old half-open-every-request probe defeated the breaker). After
        # cooldown the next request is the probe.
        return self._circuit_open(adapter.name)

    def complete(self, messages, preferred=None, tools=None, temperature=0.7,
                 max_tokens=None, min_context_tokens=0):
        errors = []
        for adapter in self._ordered(preferred, require_tool_calls=bool(tools),
                                     min_context_tokens=min_context_tokens):
            if not adapter.configured:
                errors.append(f"{adapter.name} not configured")
                continue
            if self._skip_circuit(adapter, preferred):
                errors.append(f"{adapter.name} circuit open")
                continue
            try:
                result = adapter.complete(messages, tools=tools,
                                          temperature=temperature, max_tokens=max_tokens)
            except ProviderError as e:
                self._record_failure(adapter.name)
                errors.append(str(e))
                continue
            self._record_success(adapter.name, result.latency_ms)
            return result
        raise ProviderError("; ".join(errors) or "no provider configured")

    def stream(self, messages, preferred=None, tools=None, temperature=0.7,
               max_tokens=None) -> Iterator[StreamChunk]:
        """Fallback only if a provider fails before its first chunk —
        never splice two providers' replies into one stream."""
        errors = []
        for adapter in self._ordered(preferred, require_streaming=True,
                                     require_tool_calls=bool(tools)):
            if not adapter.configured:
                errors.append(f"{adapter.name} not configured")
                continue
            if self._skip_circuit(adapter, preferred):
                errors.append(f"{adapter.name} circuit open")
                continue
            produced = False
            started = time.monotonic()
            try:
                for chunk in adapter.stream(messages, tools=tools,
                                            temperature=temperature,
                                            max_tokens=max_tokens):
                    if chunk.delta or chunk.tool_calls:
                        produced = True
                    yield chunk
            except ProviderError as e:
                self._record_failure(adapter.name)
                if produced:
                    raise
                errors.append(str(e))
                continue
            if produced:
                self._record_success(adapter.name,
                                     int((time.monotonic() - started) * 1000))
                return
            self._record_failure(adapter.name)
            errors.append(f"{adapter.name} returned empty stream")
        raise ProviderError("; ".join(errors) or "no provider configured")


_gateway = None


def get_gateway() -> ModelGateway:
    """Process-wide gateway so health/circuit state survives requests."""
    global _gateway
    if _gateway is None:
        _gateway = ModelGateway()
    return _gateway
