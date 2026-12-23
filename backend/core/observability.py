"""Lightweight observability (Phase 8): request ids, structured
redacted request logs, and a hard request-body size cap.

OpenTelemetry is *planned*, not added: no heavy dependency until a
collector/host decision exists. These hooks (request id + structured
JSON log lines) are the seam a future OTel exporter would use.
"""
import json
import logging
import re
import time
import uuid

from fastapi.responses import JSONResponse

from core.config import settings
from core.redact import redact_text

log = logging.getLogger("aegis.requests")
_RID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def structured_log_line(**fields) -> str:
    """One JSON log line with secret redaction applied to every value."""
    safe = {k: redact_text(str(v)) if isinstance(v, str) else v
            for k, v in fields.items()}
    return json.dumps(safe, default=str)


class BodySizeLimitMiddleware:
    """Reject oversized bodies (413) before handlers parse them.

    Counts actual streamed bytes, so a lying/absent Content-Length
    cannot bypass it.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = settings.max_request_body_bytes
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length", b"").decode(errors="ignore")
        if declared.isdigit() and int(declared) > limit:
            return await JSONResponse(
                {"detail": "Request body too large"}, status_code=413
            )(scope, receive, send)
        seen = {"n": 0, "over": False}

        async def counting_receive():
            msg = await receive()
            if msg["type"] == "http.request":
                seen["n"] += len(msg.get("body") or b"")
                if seen["n"] > limit:
                    seen["over"] = True
                    # Drain signal: empty final chunk so the app stops;
                    # response is replaced below if it tries to reply.
                    return {"type": "http.request", "body": b"",
                            "more_body": False}
            return msg

        async def guarded_send(msg):
            if seen["over"]:
                if msg["type"] == "http.response.start":
                    await send({"type": "http.response.start", "status": 413,
                                "headers": [(b"content-type",
                                             b"application/json")]})
                    await send({"type": "http.response.body",
                                "body": b'{"detail":"Request body too large"}'})
                return
            await send(msg)

        await self.app(scope, counting_receive, guarded_send)


class RequestIdMiddleware:
    """Assign/propagate X-Request-ID and emit one redacted log line."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        incoming = headers.get(b"x-request-id", b"").decode(errors="ignore")
        rid = incoming if _RID.match(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = rid
        start = time.monotonic()
        status = {"code": None}

        async def send_with_id(msg):
            if msg["type"] == "http.response.start":
                status["code"] = msg["status"]
                hdrs = [(k, v) for k, v in msg.get("headers", [])
                        if k.lower() != b"x-request-id"]
                hdrs.append((b"x-request-id", rid.encode()))
                msg = {**msg, "headers": hdrs}
            await send(msg)

        await self.app(scope, receive, send_with_id)
        log.info(structured_log_line(
            event="http_request", request_id=rid,
            method=scope.get("method"), path=scope.get("path"),
            status=status["code"],
            duration_ms=round((time.monotonic() - start) * 1000, 1)))
