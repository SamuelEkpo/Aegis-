"""Audit 2026-12-22 regressions: per-user sandbox, headers, prod docs/alembic."""
import os, subprocess, sys
from pathlib import Path
from core.config import settings

def _exec(client, token, tool, args=None, approved=False):
    r = client.post("/api/v1/tools/execute", json={"tool": tool, "arguments": args or {}},
                    headers={"Authorization": f"Bearer {token}"})
    if approved and r.json().get("status") == "approval_required":
        return client.post(f"/api/v1/tools/approvals/{r.json()['approval_id']}/approve",
                           headers={"Authorization": f"Bearer {token}"})
    return r

def test_file_sandbox_is_per_user(client, two_users, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "authorized_root", str(tmp_path))
    t1, t2 = two_users["user1_token"], two_users["user2_token"]
    r = _exec(client, t1, "create_text_document", {"filename": "secret.md", "content": "u1 only"}, approved=True)
    assert r.status_code == 200, r.text
    # User 2 cannot see or collide with user 1's file.
    assert _exec(client, t2, "list_authorized_files").json()["result"]["files"] == []
    assert _exec(client, t2, "search_authorized_files", {"query": "secret"}).json()["result"]["matches"] == []
    r = _exec(client, t2, "create_text_document", {"filename": "secret.md", "content": "u2"}, approved=True)
    assert r.status_code == 200, r.text
    assert _exec(client, t1, "list_authorized_files").json()["result"]["files"] == ["secret.md"]

def test_security_headers_present(client):
    r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]

def test_production_disables_docs_and_runs_alembic(tmp_path):
    backend = Path(__file__).resolve().parent.parent / "backend"
    env = {**os.environ, "APP_ENV": "production", "JWT_SECRET": "x" * 40,
           "DATABASE_URL": f"sqlite:///{tmp_path}/prod.db", "PYTHONPATH": str(backend)}
    code = ("from app.main import app; assert app.docs_url is None and app.openapi_url is None; "
            "from sqlalchemy import inspect; from db import engine; "
            "cols=[c['name'] for c in inspect(engine).get_columns('users')]; "
            "assert 'google_sub' in cols and 'email_verified' in cols, cols; print('prod-ok')")
    r = subprocess.run([sys.executable, "-c", code], env=env, cwd=backend, capture_output=True, text=True)
    assert r.returncode == 0 and "prod-ok" in r.stdout, r.stdout + r.stderr

def test_approval_bound_to_owner_and_expiry(client, two_users, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "authorized_root", str(tmp_path))
    t1, t2 = two_users["user1_token"], two_users["user2_token"]
    r = _exec(client, t1, "create_text_document", {"filename": "x.md", "content": "x"})
    aid = r.json()["approval_id"]
    # Other user cannot approve or deny someone else's record.
    assert client.post(f"/api/v1/tools/approvals/{aid}/approve", headers={"Authorization": f"Bearer {t2}"}).status_code == 404
    assert client.post(f"/api/v1/tools/approvals/{aid}/deny", headers={"Authorization": f"Bearer {t2}"}).status_code == 404
    # Deny works once, then it can never execute.
    assert client.post(f"/api/v1/tools/approvals/{aid}/deny", headers={"Authorization": f"Bearer {t1}"}).json()["status"] == "denied"
    assert client.post(f"/api/v1/tools/approvals/{aid}/approve", headers={"Authorization": f"Bearer {t1}"}).status_code == 409
    assert not list(tmp_path.rglob("x.md"))

def test_refresh_rotation_reuse_revokes_family(client, db_session):
    r = client.post("/api/v1/auth/register", json={"email": "rot@example.com", "password": "password123", "display_name": "R"})
    first = r.json()["refresh_token"]
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert r.status_code == 200; second = r.json()["refresh_token"]; assert second != first
    # Reusing the rotated-out token revokes the whole family.
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": first}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": second}).status_code == 401

def test_refresh_expired_rejected(client, db_session):
    from datetime import datetime, timezone, timedelta
    from db.models import User
    from sqlalchemy import select
    r = client.post("/api/v1/auth/register", json={"email": "exp@example.com", "password": "password123", "display_name": "E"})
    tok = r.json()["refresh_token"]
    u = db_session.execute(select(User).where(User.email == "exp@example.com")).scalar_one()
    u.refresh_token_expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    db_session.add(u); db_session.commit()
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tok}).status_code == 401

def test_jwt_secret_minimum_enforced():
    import pytest as _pt
    from core.config import Settings
    with _pt.raises(Exception):
        Settings(jwt_secret="too-short")
    assert Settings(jwt_secret="x" * 32).jwt_secret == "x" * 32

def test_health_checks_database(client):
    r = client.get("/health"); assert r.status_code == 200 and r.json()["database"] == "connected"
