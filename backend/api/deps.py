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
from db.models import User, UserSession
password_hasher = PasswordHasher()
pwd_context = password_hasher
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
def verify_password(plain, hashed):
    try: return password_hasher.verify(hashed, plain)
    except Exception: return False
def get_password_hash(p): return password_hasher.hash(p)
def _hash_refresh_token(t): return hashlib.sha256(t.encode()).hexdigest()
def create_access_token(subject, expires_delta=None, session_id=None):
    now=datetime.now(timezone.utc); exp=now+(expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    claims={"sub":str(subject),"iat":now,"exp":exp}
    if session_id is not None: claims["sid"]=str(session_id)
    return jwt.encode(claims, settings.jwt_secret, algorithm=settings.jwt_algorithm)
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
    # Phase 1: access tokens are bound to a per-device session. Revoking
    # that session (logout / lost device) invalidates the access token
    # immediately instead of waiting for JWT expiry. Tokens without a
    # sid predate Phase 1 and are rejected: sign in again.
    sid=payload.get("sid")
    if not sid: raise HTTPException(status.HTTP_401_UNAUTHORIZED,"Invalid authentication credentials")
    try: sess=session.get(UserSession,uuid.UUID(str(sid)))
    except Exception: sess=None
    if sess is None or sess.user_id!=user.id or sess.revoked_at is not None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED,"Invalid authentication credentials")
    exp=sess.expires_at
    if exp is not None and exp.tzinfo is None: exp=exp.replace(tzinfo=timezone.utc)
    if exp is None or exp<=datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED,"Invalid authentication credentials")
    user._session_id=sess.id
    return user
get_current_user=_get_current_user
CurrentUserDep = Annotated[User, Depends(_get_current_user)]
