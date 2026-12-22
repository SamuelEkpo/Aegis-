import os
os.environ.setdefault("DATABASE_URL","sqlite:///:memory:")
os.environ.setdefault("JWT_SECRET","test-secret-12345-12345-12345-12345")
os.environ.setdefault("AUTH_RATE_LIMIT_PER_MINUTE","1000")
os.environ.setdefault("RATE_LIMIT_PER_MINUTE","10000")
import pytest
from fastapi.testclient import TestClient
from db.base import Base
from db import engine, SessionLocal
from db.models import User
from api.deps import password_hasher
@pytest.fixture()
def db_session():
    Base.metadata.drop_all(bind=engine); Base.metadata.create_all(bind=engine)
    s=SessionLocal()
    try: yield s
    finally: s.close()
@pytest.fixture()
def client(db_session):
    from app.main import app
    return TestClient(app)
@pytest.fixture()
def db_session_with_data(db_session):
    u=User(email="alice@example.com",password_hash=password_hasher.hash("password123"),display_name="Alice",is_active=True)
    db_session.add(u); db_session.commit(); db_session.refresh(u); return u
@pytest.fixture()
def regular_user_token(client, db_session_with_data):
    r=client.post("/api/v1/auth/login",json={"email":"alice@example.com","password":"password123"}); assert r.status_code==200, r.text
    return r.json()["access_token"]
@pytest.fixture()
def two_users(client, db_session):
    out={}
    for n in (1,2):
        r=client.post("/api/v1/auth/register",json={"email":f"user{n}@example.com","password":"password123","display_name":f"User{n}"}); assert r.status_code==201, r.text
        out[f"user{n}_token"]=r.json()["access_token"]; out[f"user{n}"]={"token":r.json()["access_token"]}
    return out
