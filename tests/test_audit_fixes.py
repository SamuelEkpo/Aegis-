"""Audit 2026-12-22 regressions: per-user sandbox, headers, prod docs/alembic."""
import os, subprocess, sys
from pathlib import Path
from core.config import settings

def _exec(client, token, tool, args=None, approved=False):
    return client.post("/api/v1/tools/execute", json={"tool": tool, "arguments": args or {}, "approved": approved},
                       headers={"Authorization": f"Bearer {token}"})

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
