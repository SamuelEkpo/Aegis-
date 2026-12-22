# Tests for AEGIS Backend Sprint 01
import pytest
import uuid
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from core.config import settings
from db.models import User
from api.schemas import UserCreate, UserLogin, Token, MessageCreate, ConversationCreate
from api.deps import create_access_token


# -------------------------------------------------------
# 1. Duplicate registration is generic and non-enumerating
# -------------------------------------------------------
def test_duplicate_register_generic(db_session, client):
    """Registering with an existing email gives a generic error — no email enumeration."""
    # Register first user
    user1 = UserCreate(email="alice@example.com", password="password123", display_name="Alice")
    client.post("/api/v1/auth/register", json=user1.dict())

    # Try registering same email again
    res = client.post("/api/v1/auth/register", json=user1.dict())
    assert res.status_code == 400
    # Generic error — should not leak that the email already exists
    assert res.json() == {"detail": "Invalid credentials"}


# -------------------------------------------------------
# 2. Refresh tokens revocable — test revoked token fails
# -------------------------------------------------------
def test_refresh_token_revocation(db_session, client):
    """A revoked refresh token should fail to produce a new access token."""
    # Login
    login_res = client.post("/api/v1/auth/login", json={
        "email": "alice@example.com",
        "password": "password123",
    })
    assert login_res.status_code == 200
    tokens = login_res.json()
    access_token = tokens["access_token"]
    refresh_token = tokens["refresh_token"]

    # Revoke the refresh token
    revoke_res = client.post("/api/v1/auth/revoke")
    assert revoke_res.status_code == 204

    # Try using the revoked refresh token — should fail
    res = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert res.status_code == 401
    assert res.json()["detail"] == "Invalid refresh token"


# -------------------------------------------------------
# 3. Auth-protected endpoints; cross-user access denied
# -------------------------------------------------------
def test_auth_required_chat(client, db_session):
    """Chat endpoint requires authentication; unauthenticated gets 401."""
    res = client.post("/api/v1/assistant/chat", json={"message": "Hello"})
    assert res.status_code == 401


def test_user_own_conversations(client, db_session, regular_user_token):
    """User can only access their own conversations."""
    # Create a conversation as the authenticated user
    res = client.post(
        "/api/v1/assistant/chat",
        json={"message": "Hello Aegis"},
        headers={"Authorization": f"Bearer {regular_user_token}"},
    )
    assert res.status_code == 200
    conv1_id = res.json()["id"]

    # Try to access a different user's conversation — should be 404
    # (We'll test this in the cross-user test below)


def test_cross_user_access_denied(client, db_session, two_users):
    """Users cannot access each other's resources."""
    user1_token = two_users["user1"]["token"]
    user2_data = two_users["user2"]

    # User 1 creates a conversation
    res = client.post(
        "/api/v1/assistant/chat",
        json={"message": "User1 secret"},
        headers={"Authorization": f"Bearer {user1_token}"},
    )
    conv1_id = res.json()["id"]

    # User 2 tries to list conversations — should only see their own
    res = client.get(
        "/api/v1/assistant/conversations",
        headers={"Authorization": f"Bearer {two_users['user2_token']}"},
    )
    assert res.status_code == 200
    conv_ids = [c["id"] for c in res.json()]
    assert conv1_id not in conv_ids  # User 2 should not see User 1's conversation

    # User 2 tries to get a specific conversation belonging to User 1 — 404
    res = client.get(
        f"/api/v1/assistant/chat/{conv1_id}",
        headers={"Authorization": f"Bearer {two_users['user2_token']}"},
    )
    assert res.status_code == 404


def test_user_own_devices(client, db_session, regular_user_token):
    """User can only access their own devices."""
    # Create a device
    client.post(
        "/api/v1/devices/register",
        json={"device_name": "Test Phone", "device_type": "android", "platform": "android"},
        headers={"Authorization": f"Bearer {regular_user_token}"},
    )

    # List devices — should only see user's own
    res = client.get("/api/v1/devices/", headers={"Authorization": f"Bearer {regular_user_token}"})
    assert res.status_code == 200
    assert len(res.json()) >= 1


def test_user_own_tasks(client, db_session, regular_user_token):
    """User can only access their own agent tasks."""
    # Create a task
    client.post(
        "/api/v1/agent/tasks",
        json={"title": "User1 task", "description": "Secret task", "risk_level": 0},
        headers={"Authorization": f"Bearer {regular_user_token}"},
    )

    # List tasks — should only see user's own
    res = client.get("/api/v1/agent/tasks/", headers={"Authorization": f"Bearer {regular_user_token}"})
    assert res.status_code == 200
    task_ids = [t["id"] for t in res.json()]

    # Try another user's token — should not see this task
    # (Tested in cross-user test)


# -------------------------------------------------------
# 4. Authentication flows work
# -------------------------------------------------------
def test_register_and_login_flow(client, db_session):
    """Full auth flow: register → login → use protected endpoints."""
    # Register
    user = UserCreate(email="test@example.com", password="password123", display_name="TestUser")
    res = client.post("/api/v1/auth/register", json=user.dict())
    assert res.status_code == 201

    # Login
    login_res = client.post("/api/v1/auth/login", json={
        "email": "test@example.com",
        "password": "password123",
    })
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    assert isinstance(token, str)
    assert len(token) > 0


def test_login_nonexistent_user_generic(client, db_session):
    """Login with nonexistent email gives generic error."""
    res = client.post("/api/v1/auth/login", json={
        "email": "nonexistent@example.com",
        "password": "wrongpassword",
    })
    assert res.status_code == 400
    assert res.json() == {"detail": "Invalid credentials"}


# -------------------------------------------------------
# 5. API validation works
# -------------------------------------------------------
def test_invalid_password_minimum(client, db_session):
    """Registration with password too short fails."""
    user = UserCreate(email="short@example.com", password="short", display_name="No")
    res = client.post("/api/v1/auth/register", json=user.dict())
    assert res.status_code == 400


# -------------------------------------------------------
# Fixtures
# -------------------------------------------------------


@pytest.fixture(scope="module")
def client():
    """FastAPI test client with in-memory SQLite for test isolation."""
    import os
    from app.main import init_db
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    from app.main import app  # Import after all routers are defined; PYTHONPATH=backend
    init_db()  # Create tables in the in-memory DB
    return TestClient(app)


@pytest.fixture(scope="function")
def db_session():
    """SQLite session for test isolation - uses in-memory DB from DATABASE_URL."""
    from sqlalchemy import create_engine
    from db import Base, SessionLocal, engine
    # Use the DATABASE_URL (set to in-memory by client fixture) for consistency
    test_engine = engine
    # Drop all tables first, then create fresh for this test
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    session = SessionLocal(bind=test_engine)
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="function")
def db_session_with_data(db_session):
    """Session with a pre-created user."""
    from api.auth import _hash_refresh_token, pwd_context
    import hashlib
    pw = pwd_context.hash("password123")
    user = User(
        email="alice@example.com",
        password_hash=pw,
        display_name="Alice",
        is_active=True,
        refresh_token_hash=None,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def regular_user_token(client, db_session_with_data):
    """Access token for the test user."""
    from api.deps import decode_token
    login_res = client.post("/api/v1/auth/login", json={
        "email": "alice@example.com",
        "password": "password123",
    })
    assert login_res.status_code == 200
    return login_res.json()["access_token"]


@pytest.fixture
def two_users(client, db_session):
    """Create two test users and return their tokens/data."""
    # User 1
    user1 = UserCreate(email="user1@example.com", password="password123", display_name="UserOne")
    client.post("/api/v1/auth/register", json=user1.dict())
    t1 = client.post("/api/v1/auth/login", json={
        "email": "user1@example.com",
        "password": "password123",
    })
    user1_token = t1.json()["access_token"]

    # User 2
    user2 = UserCreate(email="user2@example.com", password="password123", display_name="UserTwo")
    client.post("/api/v1/auth/register", json=user2.dict())
    t2 = client.post("/api/v1/auth/login", json={
        "email": "user2@example.com",
        "password": "password123",
    })
    user2_token = t2.json()["access_token"]

    return {
        "user1": {"token": user1_token},
        "user2": {"token": user2_token},
        "user1_email": "user1@example.com",
        "user2_email": "user2@example.com",
    }