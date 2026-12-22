# Auth router — register, login, token refresh
import secrets
import hashlib
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Annotated

from core.config import settings
from db import get_session
from db.models import User
from api.deps import SessionDep, CurrentUserDep, _hash_refresh_token, pwd_context, password_hasher
from api.schemas import UserCreate, UserLogin
from api.deps import SessionDep, CurrentUserDep

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/register")
def register(
    user_in: UserCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> dict:
    """Register a new user. Generic error to prevent email enumeration."""
    # Check if user exists with generic error — no email enumeration
    stmt = select(User).where(User.email == user_in.email.lower())
    existing = session.execute(stmt).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid credentials",
        )

    # Create new user
    password_hash = password_hasher.hash(user_in.password)
    user = User(
        email=user_in.email.lower(),
        password_hash=password_hash,
        display_name=user_in.display_name,
        is_active=True,
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    # Create initial access token
    access_token = create_access_token(user.id)

    # Issue refresh token and store its hash
    refresh_token = secrets.token_urlsafe(32)
    user.refresh_token_hash = _hash_refresh_token(refresh_token)
    session.add(user)
    session.commit()

    return {"access_token": access_token, "refresh_token": refresh_token,
            "expires_in": settings.access_token_expire_minutes * 60}


@router.post("/login")
def login(
    user_in: UserLogin,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> dict:
    """Login and issue access + refresh tokens. Generic error to prevent email enumeration."""
    stmt = select(User).where(User.email == user_in.email.lower())
    user = session.execute(stmt).scalar_one_or_none()
    if not user or not verify_password(user_in.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid credentials",
        )

    # Issue refresh token and store its hash
    refresh_token = secrets.token_urlsafe(32)
    user.refresh_token_hash = _hash_refresh_token(refresh_token)
    session.add(user)
    session.commit()

    access_token = create_access_token(user.id)

    return {"access_token": access_token, "refresh_token": refresh_token,
            "expires_in": settings.access_token_expire_minutes * 60}


@router.post("/refresh")
def refresh(
    refresh_token: str,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> dict:
    """Refresh access token using refresh token. Revoked tokens fail."""
    # Hash the provided refresh token and compare with stored hash
    provided_hash = _hash_refresh_token(refresh_token)
    user = session.query(User).filter(User.refresh_token_hash == provided_hash).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    # Rotate refresh token: invalidate old, issue new
    new_refresh_token = secrets.token_urlsafe(32)
    user.refresh_token_hash = _hash_refresh_token(new_refresh_token)
    session.add(user)
    session.commit()

    access_token = create_access_token(user.id)

    return {"access_token": access_token, "refresh_token": new_refresh_token,
            "expires_in": settings.access_token_expire_minutes * 60}