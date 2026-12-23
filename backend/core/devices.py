"""Phase 6 device ecosystem core: pairing, credentials, command allowlist.

Security rules (docs/v2/08_DEVICE_INTEGRATION.md):
- Only hashes are stored for fingerprints, pairing/handoff codes and
  device credentials. Raw values are shown once and never logged.
- Device commands are a closed allowlist with per-type payload
  validation. There is deliberately NO shell, NO accessibility
  automation and NO arbitrary intent/app launch: open_app is a request
  for an allowlisted app name that the device client may honour.
- Platforms are web/android only. Windows/desktop stays excluded
  (Samuel has no laptop; do not re-add until he restores it).
"""
from __future__ import annotations

import hashlib
import json
import secrets

PLATFORMS = ("web", "android")
TRUST_LEVELS = ("unverified", "registered", "paired", "trusted")
PERMISSIONS = ("notify", "status", "sync", "open_app", "execute_jobs")
DEFAULT_PERMISSIONS = ["notify", "status", "sync"]

PAIRING_TTL_MINUTES = 10
HANDOFF_TTL_MINUTES = 10
CREDENTIAL_TTL_DAYS = 90
COMMAND_TTL_MINUTES = 15
JOB_TTL_MINUTES = 60
JOB_LEASE_MINUTES = 5
# Failed code redemptions per source IP per window before 429.
CODE_ATTEMPT_LIMIT = 10
CODE_ATTEMPT_WINDOW_MINUTES = 10

# command_type -> (risk_level, required_permission)
COMMAND_TYPES = {
    "get_status": (0, "status"),
    "notify": (1, "notify"),
    "sync_now": (1, "sync"),
    # Opening an app on the phone is a visible device action: risk 3,
    # so queueing needs the owner's explicit confirmation (the owner
    # queueing it IS the human decision; a model proposal would need
    # an ApprovalRequest instead and has no path here).
    "open_app": (3, "open_app"),
}
ALLOWED_APPS = {"settings", "camera", "files", "browser", "calendar",
                "clock", "messages", "phone"}

_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O/1/I/L


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def fingerprint_hash(raw: str) -> str:
    """Hash a raw device fingerprint. Clients should preferably send a
    pre-computed fingerprint_hash so the raw identifier never leaves
    the device; if they send raw, it is hashed here and never stored."""
    return hashlib.sha256(f"aegis-device-fp:{raw}".encode()).hexdigest()


def new_pairing_code() -> str:
    raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(10))
    return f"{raw[:5]}-{raw[5:]}"


def normalize_code(code: str) -> str:
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


def code_hash(code: str) -> str:
    return hash_secret("aegis-code:" + normalize_code(code))


def new_device_credential() -> str:
    return "aegis_dev_" + secrets.token_urlsafe(32)


def new_handoff_code() -> str:
    return "aegis_ho_" + secrets.token_urlsafe(18)


def valid_permissions(values) -> list:
    out = []
    for v in values or []:
        if v not in PERMISSIONS:
            raise ValueError(f"Unknown device permission: {v}")
        if v not in out:
            out.append(v)
    return out


def validate_command_payload(command_type: str, payload: dict) -> dict:
    """Per-type bounded payload. Unknown keys are rejected, never passed
    through to a device."""
    payload = dict(payload or {})
    if command_type == "notify":
        if set(payload) - {"title", "body"}:
            raise ValueError("notify payload allows title/body only")
        title = str(payload.get("title", "")).strip()
        if not title or len(title) > 120:
            raise ValueError("notify title required (max 120 chars)")
        body = str(payload.get("body", ""))[:500]
        return {"title": title, "body": body}
    if command_type == "open_app":
        if set(payload) - {"application"}:
            raise ValueError("open_app payload allows application only")
        app = str(payload.get("application", "")).lower().strip()
        if app not in ALLOWED_APPS:
            raise ValueError("application not allowlisted")
        return {"application": app}
    if command_type in ("get_status", "sync_now"):
        if payload:
            raise ValueError(f"{command_type} takes no payload")
        return {}
    raise ValueError(f"Command type not allowlisted: {command_type}")


def bounded_json(value, max_chars: int = 4000):
    """Validate a device-reported result is small JSON. Returns it or
    raises ValueError. Device results are reports, not proof."""
    if value is None:
        return None
    encoded = json.dumps(value, default=str)
    if len(encoded) > max_chars:
        raise ValueError(f"result too large (max {max_chars} chars)")
    return json.loads(encoded)
