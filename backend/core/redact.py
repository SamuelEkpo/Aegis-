"""Secret redaction before content leaves AEGIS for an external provider.

Defence in depth, not a guarantee: pattern-based, applied to every message
the gateway sends out. The stored conversation keeps the user's original
text; only the outbound copy is redacted.
"""
import re

_PATTERNS = [
    # Provider-style API keys
    (re.compile(r"\bnvapi-[A-Za-z0-9_\-]{8,}"), "[redacted-api-key]"),
    (re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{16,}"), "[redacted-api-key]"),
    (re.compile(r"\bAIza[A-Za-z0-9_\-]{20,}"), "[redacted-api-key]"),
    (re.compile(r"\bxai-[A-Za-z0-9_\-]{16,}"), "[redacted-api-key]"),
    (re.compile(r"\bghp_[A-Za-z0-9]{20,}"), "[redacted-token]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"), "[redacted-token]"),
    # Authorization headers / bearer tokens
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{12,}"), "Bearer [redacted]"),
    # key=value style secrets
    (re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|"
                r"password|passwd|secret|client[_-]?secret)\s*[:=]\s*\S+"),
     r"\1=[redacted]"),
    # JWTs
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
     "[redacted-jwt]"),
    # PEM private key blocks
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
                re.DOTALL), "[redacted-private-key]"),
]


def redact_text(text: str) -> str:
    if not text:
        return text
    out = text
    for pattern, replacement in _PATTERNS:
        out = pattern.sub(replacement, out)
    return out


def redact_messages(messages):
    return [{**m, "content": redact_text(m.get("content") or "")}
            for m in messages]
