"""Google sign-in: verified-token upsert, no fake auth."""
import api.auth as auth_module
from api.google_auth import GoogleAuthError
from core.config import settings
from db.models import User
from sqlalchemy import select

CLAIMS = {"sub": "google-sub-1", "email": "Samuel@Example.com",
          "email_verified": True, "name": "Samuel",
          "iss": "https://accounts.google.com"}

def test_google_signin_creates_then_reuses_user(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "test-client-id")
    monkeypatch.setattr(auth_module, "verify_google_id_token", lambda t: dict(CLAIMS))
    r1 = client.post("/api/v1/auth/google", json={"id_token": "x" * 20})
    assert r1.status_code == 200, r1.text
    assert r1.json()["access_token"]
    r2 = client.post("/api/v1/auth/google", json={"id_token": "x" * 20})
    assert r2.status_code == 200
    users = db_session.execute(select(User)).scalars().all()
    assert len(users) == 1
    assert users[0].google_sub == "google-sub-1"
    assert users[0].email == "samuel@example.com"
    assert users[0].password_hash is None
    # Issued token works on a protected endpoint.
    r = client.get("/api/v1/tools", headers={"Authorization": f"Bearer {r2.json()['access_token']}"})
    assert r.status_code == 200

def test_google_invalid_token_401(client, db_session, monkeypatch):
    def bad(t): raise GoogleAuthError("invalid")
    monkeypatch.setattr(auth_module, "verify_google_id_token", bad)
    r = client.post("/api/v1/auth/google", json={"id_token": "x" * 20})
    assert r.status_code == 401

def test_google_unconfigured_503(client, db_session, monkeypatch):
    def nc(t): raise GoogleAuthError("not_configured")
    monkeypatch.setattr(auth_module, "verify_google_id_token", nc)
    r = client.post("/api/v1/auth/google", json={"id_token": "x" * 20})
    assert r.status_code == 503

def test_google_email_collision_never_links_unverified_password_account(client, db_session, monkeypatch):
    # Attacker pre-registers victim's email (unverified), victim uses Google.
    r = client.post("/api/v1/auth/register", json={"email": "victim@example.com", "password": "attacker-pass-1", "display_name": "Attacker"})
    assert r.status_code == 201
    claims = {"sub": "victim-google-sub", "email": "victim@example.com", "email_verified": True, "name": "Victim"}
    monkeypatch.setattr(auth_module, "verify_google_id_token", lambda t: dict(claims))
    r = client.post("/api/v1/auth/google", json={"id_token": "x" * 20})
    assert r.status_code == 409, r.text
    user = db_session.execute(select(User).where(User.email == "victim@example.com")).scalar_one()
    db_session.refresh(user)
    assert user.google_sub is None and user.email_verified is False

def test_google_link_requires_authenticated_owner(client, db_session, monkeypatch):
    r = client.post("/api/v1/auth/register", json={"email": "owner@example.com", "password": "owner-pass-123", "display_name": "Owner"})
    token = r.json()["access_token"]
    claims = {"sub": "owner-google-sub", "email": "owner@example.com", "email_verified": True, "name": "Owner"}
    monkeypatch.setattr(auth_module, "verify_google_id_token", lambda t: dict(claims))
    # Unauthenticated link attempt rejected.
    assert client.post("/api/v1/auth/google/link", json={"id_token": "x" * 20}).status_code == 401
    r = client.post("/api/v1/auth/google/link", json={"id_token": "x" * 20},
                    headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json()["linked"] is True
    # Now Google sign-in works and reuses the same account.
    r = client.post("/api/v1/auth/google", json={"id_token": "x" * 20})
    assert r.status_code == 200
    users = db_session.execute(select(User)).scalars().all()
    assert len(users) == 1 and users[0].email_verified is True
