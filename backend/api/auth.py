import secrets
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from pydantic import BaseModel
from core.config import settings
from db.models import User
from api.deps import SessionDep, CurrentUserDep, _hash_refresh_token, password_hasher, verify_password, create_access_token
from api.schemas import UserCreate, UserLogin, GoogleLogin, Token
from api.google_auth import verify_google_id_token, GoogleAuthError
router=APIRouter(tags=["auth"])
class RefreshIn(BaseModel): refresh_token: str
def _issue(user, session, rotate=False):
    refresh=secrets.token_urlsafe(48)
    user.prev_refresh_token_hash = user.refresh_token_hash if rotate else None
    user.refresh_token_hash=_hash_refresh_token(refresh)
    user.refresh_token_expires_at=datetime.now(timezone.utc)+timedelta(days=settings.refresh_token_expire_days)
    session.add(user); session.commit()
    return {"access_token":create_access_token(user.id),"refresh_token":refresh,"token_type":"bearer","expires_in":settings.access_token_expire_minutes*60}
@router.post("/register", status_code=201, response_model=Token)
def register(user_in: UserCreate, session: SessionDep):
    if session.execute(select(User).where(User.email==user_in.email.lower())).scalar_one_or_none():
        raise HTTPException(400,"Invalid credentials")
    user=User(email=user_in.email.lower(),password_hash=password_hasher.hash(user_in.password),display_name=user_in.display_name,is_active=True,email_verified=False)
    session.add(user); session.commit(); session.refresh(user); return _issue(user,session)
@router.post("/login", response_model=Token)
def login(user_in: UserLogin, session: SessionDep):
    user=session.execute(select(User).where(User.email==user_in.email.lower())).scalar_one_or_none()
    if not user or not user.password_hash or not verify_password(user_in.password,user.password_hash): raise HTTPException(400,"Invalid credentials")
    return _issue(user,session)
@router.post("/refresh", response_model=Token)
def refresh(body: RefreshIn, session: SessionDep):
    h=_hash_refresh_token(body.refresh_token)
    user=session.execute(select(User).where(User.refresh_token_hash==h)).scalar_one_or_none()
    if user is None:
        # Reuse of a rotated-out token = possible theft: revoke the family.
        reused=session.execute(select(User).where(User.prev_refresh_token_hash==h)).scalar_one_or_none()
        if reused is not None:
            reused.refresh_token_hash=None; reused.prev_refresh_token_hash=None; reused.refresh_token_expires_at=None
            session.add(reused); session.commit()
        raise HTTPException(401,"Invalid refresh token")
    exp=user.refresh_token_expires_at
    if exp is not None and exp.tzinfo is None: exp=exp.replace(tzinfo=timezone.utc)
    if not user.is_active or exp is None or exp<=datetime.now(timezone.utc):
        raise HTTPException(401,"Invalid refresh token")
    return _issue(user,session,rotate=True)
@router.post("/revoke", status_code=204)
def revoke(session: SessionDep, current_user: CurrentUserDep):
    current_user.refresh_token_hash=None; current_user.prev_refresh_token_hash=None; current_user.refresh_token_expires_at=None; session.add(current_user); session.commit()

@router.post("/google", response_model=Token)
def google_login(body: GoogleLogin, session: SessionDep):
    """Single Google sign-in: verify ID token, upsert user, issue AEGIS tokens."""
    try:
        claims = verify_google_id_token(body.id_token)
    except GoogleAuthError as exc:
        if str(exc) == "not_configured":
            raise HTTPException(503, "Google sign-in not configured")
        raise HTTPException(401, "Invalid Google credential")
    email = claims["email"].lower(); sub = claims["sub"]
    user = session.execute(select(User).where(User.google_sub == sub)).scalar_one_or_none()
    if user is None:
        # Never link by email alone: /register does not verify email ownership,
        # so an attacker could pre-register a victim's address and inherit the
        # victim's Google identity. Existing accounts link explicitly while
        # authenticated via POST /auth/google/link.
        existing = session.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(409, "An account with this email already exists. Sign in with your password, then link Google from your account.")
        user = User(email=email, password_hash=None, google_sub=sub,
                    display_name=claims.get("name"), is_active=True, email_verified=True)
        session.add(user)
    elif claims.get("name") and not user.display_name:
        user.display_name = claims["name"]
    if not user.is_active:
        raise HTTPException(401, "Invalid Google credential")
    session.commit(); session.refresh(user)
    return _issue(user, session)


@router.post("/google/link")
def google_link(body: GoogleLogin, session: SessionDep, current_user: CurrentUserDep):
    """Link a Google identity to the authenticated account (explicit merge)."""
    try:
        claims = verify_google_id_token(body.id_token)
    except GoogleAuthError as exc:
        if str(exc) == "not_configured":
            raise HTTPException(503, "Google sign-in not configured")
        raise HTTPException(401, "Invalid Google credential")
    if claims["email"].lower() != current_user.email.lower():
        raise HTTPException(403, "Google email does not match this account")
    other = session.execute(select(User).where(User.google_sub == claims["sub"])).scalar_one_or_none()
    if other is not None and other.id != current_user.id:
        raise HTTPException(409, "This Google account is already linked to another user")
    current_user.google_sub = claims["sub"]
    current_user.email_verified = True
    session.add(current_user); session.commit()
    return {"linked": True, "email_verified": True}
