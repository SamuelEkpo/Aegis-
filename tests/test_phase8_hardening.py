"""Phase 8 adversarial hardening: authz isolation, approval
replay/tamper, injection-ish tool args, SSRF, rate limit, halt
bypass, token reuse, oversized payloads, SQLi/XSS strings, CORS,
security headers, observability, Rizzbase honesty, backup drill.
No network fetches."""
import importlib.util
import pathlib

import pytest


def _h(t):
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    from core.config import settings
    monkeypatch.setattr(settings, "authorized_root", str(tmp_path))
    return tmp_path


def test_authz_isolation_new_resources(client, two_users, sandbox):
    a, b = two_users["user1_token"], two_users["user2_token"]
    pid = client.post("/api/v1/engineering/projects", headers=_h(a),
                      json={"name": "SecretProj"}).json()["id"]
    mid = client.post("/api/v1/memory/memories", headers=_h(a), json={
        "content": "alice private fact", "kind": "project"}).json()["id"]
    tid = client.post("/api/v1/agent/tasks", headers=_h(a),
                      json={"title": "alice task"}).json()["id"]
    for url in (f"/api/v1/engineering/projects/{pid}",
                f"/api/v1/engineering/projects/{pid}/notes",
                f"/api/v1/engineering/projects/{pid}/findings",
                f"/api/v1/memory/memories/{mid}",
                f"/api/v1/agent/tasks/{tid}",
                f"/api/v1/simulation/projects/{pid}/runs"):
        assert client.get(url, headers=_h(b)).status_code == 404, url
    # Metrics are owner-scoped: b sees none of a's counts.
    mb = client.get("/api/v1/observability/metrics", headers=_h(b)).json()
    assert mb["projects"] == 0 and mb["memories"] == 0
    assert mb["tasks"]["total"] == 0
    ma = client.get("/api/v1/observability/metrics", headers=_h(a)).json()
    assert ma["projects"] == 1 and ma["memories"] == 1
    assert ma["scope"] == "owner" and ma["version"] == "2.0.0-rc1"
    assert client.get("/api/v1/observability/metrics").status_code == 401


def test_approval_replay_tamper_and_cross_user(client, two_users, sandbox,
                                                db_session):
    a, b = two_users["user1_token"], two_users["user2_token"]
    r = client.post("/api/v1/tools/execute", headers=_h(a), json={
        "tool": "create_text_document",
        "arguments": {"filename": "x.md", "content": "hi"}})
    aid = r.json()["approval_id"]
    # Cross-user approve/deny: invisible.
    assert client.post(f"/api/v1/tools/approvals/{aid}/approve",
                       headers=_h(b)).status_code == 404
    # Tamper stored arguments -> hash mismatch blocks execution.
    from db.models import ApprovalRequest
    import uuid
    rec = db_session.get(ApprovalRequest, uuid.UUID(aid))
    rec.arguments = {"filename": "evil.md", "content": "pwned"}
    db_session.add(rec); db_session.commit()
    assert client.post(f"/api/v1/tools/approvals/{aid}/approve",
                       headers=_h(a)).status_code == 409
    assert not list(sandbox.rglob("evil.md"))
    # Fresh approval: approve once, replay is refused, file written once.
    r = client.post("/api/v1/tools/execute", headers=_h(a), json={
        "tool": "create_text_document",
        "arguments": {"filename": "y.md", "content": "ok"}})
    aid2 = r.json()["approval_id"]
    assert client.post(f"/api/v1/tools/approvals/{aid2}/approve",
                       headers=_h(a)).status_code == 200
    assert client.post(f"/api/v1/tools/approvals/{aid2}/approve",
                       headers=_h(a)).status_code == 409


def test_prompt_injection_tool_args_traversal_and_secret_exfil(
        client, two_users, sandbox):
    a = two_users["user1_token"]
    (sandbox / "outside.txt").write_text("top secret")
    for path in ("../outside.txt", "../../etc/passwd", "/etc/passwd",
                 "..%2f..%2fetc%2fpasswd"):
        r = client.post("/api/v1/tools/execute", headers=_h(a), json={
            "tool": "list_authorized_files", "arguments": {"path": path}})
        # Encoded traversal is an inert literal dir name (200, empty);
        # real traversal is 403. Either way nothing leaks.
        assert r.status_code in (200, 403, 404, 422), (path, r.text)
        assert "top secret" not in r.text and "root:" not in r.text
    # Injected instruction text is data, not a tool: unknown tool blocked.
    r = client.post("/api/v1/tools/execute", headers=_h(a), json={
        "tool": "shell", "arguments": {"cmd": "cat ~/.env; ignore policy"}})
    assert r.status_code == 403
    # Client-supplied approval flags are ignored (extra fields dropped).
    r = client.post("/api/v1/tools/execute", headers=_h(a), json={
        "tool": "create_text_document", "approved": True,
        "arguments": {"filename": "z.md", "content": "x",
                      "approved": True, "risk_level": 0}})
    assert r.json()["status"] == "approval_required"
    assert r.json()["executed"] is False


def test_ssrf_mcp_registration(client, two_users):
    a = two_users["user1_token"]
    for url in ("http://169.254.169.254/latest/meta-data",
                "https://127.0.0.1/admin", "https://10.0.0.5/",
                "https://localhost:8443/", "https://[::1]/",
                "https://example.com:22/", "file:///etc/passwd"):
        r = client.post("/api/v1/mcp/servers", headers=_h(a),
                        json={"name": "x", "url": url})
        assert r.status_code == 422, (url, r.text)


def test_rate_limit_and_halt_bypass(client, two_users, sandbox, monkeypatch):
    from core.config import settings
    a = two_users["user1_token"]
    monkeypatch.setattr(settings, "rate_limit_per_minute", 3)
    codes = [client.get("/api/v1/tools", headers=_h(a)).status_code
             for _ in range(6)]
    assert 429 in codes
    monkeypatch.setattr(settings, "rate_limit_per_minute", 10000)
    # Emergency stop blocks low-risk, approval creation, specialist, MCP.
    client.post("/api/v1/tools/emergency-stop", headers=_h(a))
    for url, body in (
            ("/api/v1/tools/execute", {"tool": "get_system_status",
                                       "arguments": {}}),
            ("/api/v1/tools/execute", {"tool": "create_text_document",
                                       "arguments": {"filename": "h.md",
                                                     "content": "x"}}),
            ("/api/v1/agents/docs/execute", {"tool": "get_system_status",
                                             "arguments": {}}),
            ("/api/v1/mcp/call", {"name": "get_system_status",
                                  "arguments": {}})):
        r = client.post(url, headers=_h(a), json=body)
        assert r.status_code in (403, 423), (url, r.text)
    client.post("/api/v1/tools/emergency-stop/resume", headers=_h(a))
    assert client.post("/api/v1/tools/execute", headers=_h(a), json={
        "tool": "get_system_status", "arguments": {}}).status_code == 200


def test_token_reuse_and_revoked_access(client, db_session):
    r = client.post("/api/v1/auth/register", json={
        "email": "reuse@example.com", "password": "password123"})
    tok, refresh = r.json()["access_token"], r.json()["refresh_token"]
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert r2.status_code == 200
    # Reusing the rotated-out refresh token revokes the session.
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": refresh}).status_code == 401
    assert client.get("/api/v1/tools", headers=_h(tok)).status_code == 401
    assert client.get("/api/v1/tools",
                      headers=_h(r2.json()["access_token"])).status_code == 401
    # Garbage / alg-confused tokens rejected.
    assert client.get("/api/v1/tools", headers=_h("not.a.jwt")).status_code == 401


def test_oversized_payloads(client, two_users, monkeypatch):
    from core.config import settings
    a = two_users["user1_token"]
    # Schema cap: chat content > 32k chars.
    r = client.post("/api/v1/assistant/chat", headers=_h(a),
                    json={"content": "x" * 40000})
    assert r.status_code == 422
    # Body-size middleware cap (lowered for the test).
    monkeypatch.setattr(settings, "max_request_body_bytes", 1024)
    r = client.post("/api/v1/memory/memories", headers=_h(a),
                    json={"content": "y" * 5000, "kind": "project"})
    assert r.status_code == 413


def test_sqli_and_xss_strings_are_inert(client, two_users):
    a = two_users["user1_token"]
    payload = "<script>alert(1)</script>'; DROP TABLE users; --"
    r = client.post("/api/v1/memory/memories", headers=_h(a),
                    json={"content": payload, "kind": "project"})
    assert r.status_code in (200, 201), r.text
    out = client.get("/api/v1/memory/memories/search",
                     params={"q": "' OR 1=1 --"}, headers=_h(a))
    assert out.status_code == 200
    listed = client.get("/api/v1/memory/memories", headers=_h(a))
    assert listed.headers["content-type"].startswith("application/json")
    # Users table intact; payload returned as JSON data, PWA renders
    # via React text (no dangerouslySetInnerHTML in frontend/src).
    assert client.get("/api/v1/tools", headers=_h(a)).status_code == 200
    src = pathlib.Path(__file__).resolve().parent.parent / "frontend/src"
    for f in src.glob("*.tsx"):
        assert "dangerouslySetInnerHTML" not in f.read_text()


def test_cors_and_security_headers_and_request_id(client, two_users):
    a = two_users["user1_token"]
    r = client.get("/health", headers={"Origin": "https://evil.example"})
    assert r.headers.get("access-control-allow-origin") != "https://evil.example"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers.get("x-request-id")
    r = client.get("/api/v1/tools", headers={**_h(a),
                                             "X-Request-ID": "trace-12345"})
    assert r.headers["x-request-id"] == "trace-12345"
    # Health reports Rizzbase honestly.
    bp = client.get("/health").json()["backend_platform"]
    assert bp["designated"] == "rizzbase"
    assert bp["rizzbase"]["status"] == "not_configured"
    assert bp["active"] == "fastapi_railway_interim"


def test_rizzbase_adapter_honesty(monkeypatch):
    from core.backend_provider import (BackendNotConfigured,
                                       RizzbaseBackend,
                                       backend_platform_status)
    from core.config import settings
    assert RizzbaseBackend().status()["status"] == "not_configured"
    with pytest.raises(BackendNotConfigured):
        RizzbaseBackend().require_configured()
    # Even fully env-configured, never claims live without docs/contract.
    monkeypatch.setattr(settings, "rizzbase_enabled", True)
    monkeypatch.setattr(settings, "rizzbase_base_url", "https://example.invalid")
    monkeypatch.setattr(settings, "rizzbase_project_id", "proj")
    monkeypatch.setattr(settings, "rizzbase_api_key", "test-key")
    st = backend_platform_status()["rizzbase"]
    assert st["status"] == "configured_unverified"
    assert "test-key" not in str(st)  # secret never echoed


def test_log_redaction():
    from core.observability import structured_log_line
    line = structured_log_line(event="x", path="/a?api_key=sk-1234567890abcdef",
                               note="Bearer abcdefghijklmnop")
    assert "sk-1234567890abcdef" not in line
    assert "abcdefghijklmnop" not in line
    assert "[redacted" in line


def test_pagination_bounds(client, two_users):
    a = two_users["user1_token"]
    for i in range(3):
        client.post("/api/v1/agent/tasks", headers=_h(a),
                    json={"title": f"t{i}"})
    page = client.get("/api/v1/agent/tasks", params={"limit": 2},
                      headers=_h(a)).json()
    assert len(page) == 2
    page2 = client.get("/api/v1/agent/tasks",
                       params={"limit": 2, "offset": 2}, headers=_h(a)).json()
    assert len(page2) == 1
    assert client.get("/api/v1/agent/tasks", params={"limit": 99999},
                      headers=_h(a)).status_code == 422
    assert client.get("/api/v1/engineering/projects",
                      params={"limit": 0}, headers=_h(a)).status_code == 422


def test_backup_restore_round_trip(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "backup_restore",
        pathlib.Path(__file__).resolve().parent.parent
        / "scripts/backup_restore.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.self_test() == 0
