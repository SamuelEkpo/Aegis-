# API dependencies — auth, user retrieval, session management
from typing import Annotated, Generator, Optional
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from datetime import datetime, timezone, timedelta
from argon2 import PasswordHasher
from jwt import PyJWTError
from sqlalchemy.orm import Session
from sqlalchemy import select
import uuid

from core.config import settings
from db.base import Base
from db import get_session
from db.models import User
from api.schemas import Token, UserPublic


# Password hashing with Argon2id using argon2-cffi directly
password_hasher = PasswordHasher()

# Alias for test compatibility (pwd_context.hash() == password_hasher.hash())
pwd_context = password_hasher


def verify_password(plain: str, hashed: str) -> bool:
    return password_hasher.verify(plain, hashed)


def get_password_hash(password: str) -> str:
    return password_hasher.hash(password)


def _hash_refresh_token(refresh_token: str) -> str:
    """Hash a refresh token using Argon2id."""
    return password_hasher.hash(refresh_token)


def create_access_token(subject: str, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token. subject is the user UUID as string."""
    expires = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(subject),
        "iat": now,
        "exp": now + expires,
    }
    encoded_jwt = jwt_encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return encoded_jwt


def decode_token(token: str) -> Optional[dict]:
    """Decode a JWT access token. Returns payload dict or None."""
    try:
        payload = jwt_decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        return payload
    except PyJWTError:
        return None


def get_session_dependency() -> Session:
    """Return a SQLAlchemy session for dependency injection."""
    return next(get_session())


# OAuth2 password bearer for token extraction from Authorization header
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def _get_current_user(
    token: str = Depends(oauth2_scheme), session: Session = Depends(get_session)
) -> User:
    """Validate a JWT token and return the User."""
    payload = decode_token(token)
    if payload is None:
        from fastapi import HTTPException
        raise Exception("Invalid authentication credentials")  # 401
    user_id: str = payload.get("sub")
    if user_id is None:
        from fastapi import HTTPException
        raise Exception("Invalid authentication credentials")  # 401
    user = session.get(User, uuid.UUID(user_id))
    if user is None:
        from fastapi import HTTPException
        raise Exception("User not found")  # 401
    if not user.is_active:
        from fastapi import HTTPException
        raise Exception("Inactive user")  # 401
    return user


# Backward-compatible export expected by backend/app/main.py
get_current_user = _get_current_user

# Shared dependency aliases for FastAPI route annotations — defined AFTER all functions above
SessionDep = Annotated[Session, Depends(get_session)]
CurrentUserDep = Annotated[User, Depends(get_current_user)]