"""Model gateway: NVIDIA NIM (primary) + Gemini (fallback).

Keys come from environment via core.config.Settings only. Never log keys
or request headers. Adapters accept an httpx transport for mocked tests.
"""
from dataclasses import dataclass
from typing import Iterable, Optional

import httpx

from core.config import settings


class ProviderError(Exception):
    """Generic provider failure; message never contains secrets."""


@dataclass(frozen=True)
class ChatResult:
    provider: str
    model: str
    content: str


@dataclass(frozen=True)
class ProviderStatus:
    provider: str
    model: str
    configured: bool
    status: str  # "configured" | "unconfigured"


def _clean(messages: Iterable[dict]) -> list[dict]:
    out = []
    for m in messages:
        role = m.get("role") or "user"
        content = (m.get("content") or "").strip()
        if content:
            out.append({"role": role, "content": content})
    if not out:
        raise ProviderError("no messages to send")
    return out


class NvidiaNimAdapter:
    name = "nvidia_nim"

    def __init__(self, api_key=None, model=None, base_url=None,
                 timeout=None, transport=None):
        self.api_key = settings.nvidia_nim_api_key if api_key is None else api_key
        self.model = model or settings.nvidia_nim_model or "z-ai/glm-5.3-flash"
        self.base_url = (base_url or settings.nvidia_nim_base_url).rstrip("/")
        self.timeout = timeout or settings.provider_timeout_seconds
        self.transport = transport

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def status(self) -> ProviderStatus:
        return ProviderStatus(self.name, self.model, self.configured,
                              "configured" if self.configured else "unconfigured")

    def complete(self, messages) -> ChatResult:
        if not self.configured:
            raise ProviderError("nvidia_nim not configured")
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as c:
                r = c.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}",
                             "Content-Type": "application/json"},
                    json={"model": self.model, "messages": _clean(messages),
                          "temperature": 0.7, "stream": False},
                )
                r.raise_for_status()
                data = r.json()
        except httpx.TimeoutException:
            raise ProviderError("nvidia_nim timed out") from None
        except httpx.HTTPError as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            raise ProviderError(f"nvidia_nim request failed ({code or 'network'})") from None
        try:
            content = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, AttributeError, TypeError):
            raise ProviderError("nvidia_nim returned no content") from None
        if not content:
            raise ProviderError("nvidia_nim returned empty content")
        return ChatResult(self.name, data.get("model") or self.model, content)


class GeminiAdapter:
    name = "gemini"

    def __init__(self, api_key=None, model=None, base_url=None,
                 timeout=None, transport=None):
        self.api_key = settings.gemini_api_key if api_key is None else api_key
        self.model = model or settings.gemini_model or "gemini-2.5-flash"
        self.base_url = (base_url or settings.gemini_base_url).rstrip("/")
        self.timeout = timeout or settings.provider_timeout_seconds
        self.transport = transport

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def status(self) -> ProviderStatus:
        return ProviderStatus(self.name, self.model, self.configured,
                              "configured" if self.configured else "unconfigured")

    def complete(self, messages) -> ChatResult:
        if not self.configured:
            raise ProviderError("gemini not configured")
        contents, system = [], []
        for m in _clean(messages):
            if m["role"] == "system":
                system.append(m["content"])
            else:
                contents.append({
                    "role": "model" if m["role"] == "assistant" else "user",
                    "parts": [{"text": m["content"]}],
                })
        if not contents:
            raise ProviderError("no messages to send")
        payload = {"contents": contents}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": "\n".join(system)}]}
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as c:
                r = c.post(
                    f"{self.base_url}/models/{self.model}:generateContent",
                    headers={"x-goog-api-key": self.api_key,
                             "Content-Type": "application/json"},
                    json=payload,
                )
                r.raise_for_status()
                data = r.json()
        except httpx.TimeoutException:
            raise ProviderError("gemini timed out") from None
        except httpx.HTTPError as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            raise ProviderError(f"gemini request failed ({code or 'network'})") from None
        try:
            parts = data["candidates"][0]["content"]["parts"]
            content = "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, AttributeError, TypeError):
            raise ProviderError("gemini returned no content") from None
        if not content:
            raise ProviderError("gemini returned empty content")
        return ChatResult(self.name, self.model, content)


class ModelGateway:
    """Try preferred/default provider first, fall back to the other."""

    def __init__(self, adapters=None, default_provider=None):
        self.adapters = adapters or [NvidiaNimAdapter(), GeminiAdapter()]
        self.default_provider = (
            default_provider or settings.default_model_provider or "nvidia_nim"
        ).lower()

    def statuses(self) -> list[ProviderStatus]:
        return [a.status() for a in self.adapters]

    @property
    def any_configured(self) -> bool:
        return any(a.configured for a in self.adapters)

    def _ordered(self, preferred: Optional[str]):
        want = (preferred or self.default_provider or "").lower()
        aliases = {"nvidia": "nvidia_nim", "nim": "nvidia_nim", "google": "gemini"}
        want = aliases.get(want, want)
        first = [a for a in self.adapters if a.name == want]
        rest = [a for a in self.adapters if a.name != want]
        if preferred and not first:
            raise ProviderError(f"unknown provider: {preferred}")
        return first + rest

    def complete(self, messages, preferred: Optional[str] = None) -> ChatResult:
        errors = []
        for adapter in self._ordered(preferred):
            if not adapter.configured:
                errors.append(f"{adapter.name} not configured")
                continue
            try:
                return adapter.complete(messages)
            except ProviderError as e:
                errors.append(str(e))
        raise ProviderError("; ".join(errors) or "no provider configured")


def get_gateway() -> ModelGateway:
    return ModelGateway()
