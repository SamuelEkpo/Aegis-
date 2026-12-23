"""Phase 1 secure core: per-device sessions, policy, emergency stop,
audit chain, atomic approvals, cookie refresh."""
from core.config import settings
from core.policy import decide_tool


def _register(client, email="p1@example.com", **kw):
    r = client.post("/api/v1/auth/register",
                    json={"email": email, "password": "password123", **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _login(client, email="p1@example.com", **kw):
    r = client.post("/api/v1/auth/login",
                    json={"email": email, "password": "password123", **kw})
    assert r.status_code == 200, r.text
    return r.json()


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


def test_two_devices_independent_sessions(client, db_session):
    a = _register(client, device_label="Galaxy A32", platform="android")
    b = _login(client, device_label="Web PWA", platform="web")
    assert a["session_id"] != b["session_id"]
    # Logging out device A kills A's access+refresh, B untouched.
    assert client.post("/api/v1/auth/revoke", headers=_h(a["access_token"])).status_code == 204
    assert client.get("/api/v1/auth/sessions", headers=_h(a["access_token"])).status_code == 401
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": a["refresh_token"]}).status_code == 401
    r = client.get("/api/v1/auth/sessions", headers=_h(b["access_token"]))
    assert r.status_code == 200
    sessions = r.json()["sessions"]
    assert len(sessions) == 1 and sessions[0]["current"] is True
    assert sessions[0]["device_label"] == "Web PWA"


def test_reuse_revokes_only_that_session(client, db_session):
    a = _register(client)
    b = _login(client)
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": a["refresh_token"]})
    assert r.status_code == 200
    rotated = r.json()["refresh_token"]
    # Reuse rotated-out token -> that session dies, other device lives.
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": a["refresh_token"]}).status_code == 401
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": rotated}).status_code == 401
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": b["refresh_token"]}).status_code == 200


def test_revoke_one_and_revoke_all(client, db_session):
    a = _register(client)
    b = _login(client)
    assert client.delete(f"/api/v1/auth/sessions/{a['session_id']}",
                         headers=_h(b["access_token"])).status_code == 204
    assert client.get("/api/v1/auth/sessions",
                      headers=_h(a["access_token"])).status_code == 401
    # Cannot revoke another user's session (404, not 403: no enumeration).
    c = _register(client, email="other@example.com")
    assert client.delete(f"/api/v1/auth/sessions/{b['session_id']}",
                         headers=_h(c["access_token"])).status_code == 404
    assert client.post("/api/v1/auth/revoke-all",
                       headers=_h(b["access_token"])).status_code == 204
    assert client.get("/api/v1/auth/sessions",
                      headers=_h(b["access_token"])).status_code == 401


def test_sidless_legacy_token_rejected(client, db_session):
    a = _register(client)
    from api.deps import create_access_token
    from db.models import User
    from sqlalchemy import select
    uid = db_session.execute(select(User).where(
        User.email == "p1@example.com")).scalar_one().id
    legacy = create_access_token(uid)  # no sid claim
    assert client.get("/api/v1/auth/sessions", headers=_h(legacy)).status_code == 401
    assert client.get("/api/v1/auth/sessions",
                      headers=_h(a["access_token"])).status_code == 200


def test_policy_decisions():
    assert decide_tool("get_system_status", 0).outcome == "allow"
    assert decide_tool("create_text_document", 3).outcome == "approval_required"
    assert decide_tool("anything", 5).outcome == "blocked"
    assert decide_tool("get_system_status", 0,
                       execution_halted=True).outcome == "halted"


def test_emergency_stop_blocks_tools_and_approvals(client, db_session, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "authorized_root", str(tmp_path))
    a = _register(client)
    h = _h(a["access_token"])
    r = client.post("/api/v1/tools/execute",
                    json={"tool": "create_text_document",
                          "arguments": {"filename": "x.md", "content": "x"}},
                    headers=h)
    aid = r.json()["approval_id"]
    assert client.post("/api/v1/tools/emergency-stop", headers=h).json() == {"execution_halted": True}
    assert client.post("/api/v1/tools/execute",
                       json={"tool": "get_system_status", "arguments": {}},
                       headers=h).status_code == 423
    assert client.post(f"/api/v1/tools/approvals/{aid}/approve",
                       headers=h).status_code == 423
    assert client.post("/api/v1/tools/emergency-stop/resume", headers=h).json() == {"execution_halted": False}
    r = client.post(f"/api/v1/tools/approvals/{aid}/approve", headers=h)
    assert r.status_code == 200, r.text
    # Double approve can never re-execute.
    assert client.post(f"/api/v1/tools/approvals/{aid}/approve",
                       headers=h).status_code == 409


def test_audit_chain_verifies_and_detects_tamper(client, db_session):
    a = _register(client)
    h = _h(a["access_token"])
    client.post("/api/v1/tools/execute",
                json={"tool": "get_system_status", "arguments": {}}, headers=h)
    r = client.get("/api/v1/auth/audit/verify", headers=h)
    assert r.status_code == 200 and r.json()["valid"] is True
    assert r.json()["checked"] >= 2
    from db.models import AuditEvent
    from sqlalchemy import select
    ev = db_session.execute(select(AuditEvent).where(
        AuditEvent.event_hash.isnot(None))).scalars().first()
    ev.action = "tampered"
    db_session.add(ev); db_session.commit()
    r = client.get("/api/v1/auth/audit/verify", headers=h)
    assert r.json()["valid"] is False


def test_cookie_refresh_when_enabled(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "auth_cookie_enabled", True)
    monkeypatch.setattr(settings, "auth_cookie_secure", False)  # http test client
    r = client.post("/api/v1/auth/register",
                    json={"email": "cookie@example.com", "password": "password123"})
    assert r.status_code == 201, r.text
    assert settings.auth_cookie_name in r.cookies
    # Refresh with cookie only, no body token.
    r = client.post("/api/v1/auth/refresh", json={})
    assert r.status_code == 200, r.text
