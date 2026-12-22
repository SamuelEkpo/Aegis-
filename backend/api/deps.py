from typing import Annotated, Optional
from datetime import datetime, timezone, timedelta
import hashlib, uuid
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import jwt
from jwt import PyJWTError
from sqlalchemy.orm import Session
from core.config import settings
from db import get_session
from db.models import User
password_hasher = PasswordHasher()
pwd_context = password_hasher
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
def verify_password(plain, hashed):
    try: return password_hasher.verify(hashed, plain)
    except Exception: return False
def get_password_hash(p): return password_hasher.hash(p)
def _hash_refresh_token(t): return hashlib.sha256(t.encode()).hexdigest()
def create_access_token(subject, expires_delta=None):
    now=datetime.now(timezone.utc); exp=now+(expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    return jwt.encode({"sub":str(subject),"iat":now,"exp":exp}, settings.jwt_secret, algorithm=settings.jwt_algorithm)
def decode_token(token):
    try: return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except PyJWTError: return None
SessionDep = Annotated[Session, Depends(get_session)]
def _get_current_user(token: Annotated[str, Depends(oauth2_scheme)], session: SessionDep) -> User:
    payload=decode_token(token)
    if not payload or not payload.get("sub"): raise HTTPException(status.HTTP_401_UNAUTHORIZED,"Invalid authentication credentials")
    try: uid=uuid.UUID(payload["sub"])
    except Exception: raise HTTPException(status.HTTP_401_UNAUTHORIZED,"Invalid authentication credentials")
    user=session.get(User,uid)
    if not user or not user.is_active: raise HTTPException(status.HTTP_401_UNAUTHORIZED,"Invalid authentication credentials")
    return user
get_current_user=_get_current_user
CurrentUserDep = Annotated[User, Depends(_get_current_user)]
