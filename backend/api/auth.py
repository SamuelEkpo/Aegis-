"""Auth with per-device sessions (Phase 1 secure core).

Every sign-in creates its own UserSession row. Refresh rotation and
reuse-revocation are scoped to that session; logout revokes only the
current device; access tokens carry the session id (sid) and die the
moment their session is revoked. Legacy user-level refresh fields are
mirrored for backward compatibility and honoured on refresh.
"""
import secrets
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import select, update

from core.audit import record_audit, verify_chain
from core.config import settings
from db.models import User, UserSession
from api.deps import (SessionDep, CurrentUserDep, _hash_refresh_token,
                      password_hasher, verify_password, create_access_token)
from api.schemas import UserCreate, UserLogin, GoogleLogin, Token
from api.google_auth import verify_google_id_token, GoogleAuthError

router = APIRouter(tags=["auth"])


class RefreshIn(BaseModel):
    refresh_token: Optional[str] = None


def _now():
    return datetime.now(timezone.utc)


def _aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


def _set_cookie(response, refresh):
    if settings.auth_cookie_enabled and response is not None:
        response.set_cookie(
            settings.auth_cookie_name, refresh, httponly=True,
            secure=settings.auth_cookie_secure,
            samesite=settings.auth_cookie_samesite,
            max_age=settings.refresh_token_expire_days * 86400,
            path="/api/v1/auth",
        )


def _clear_cookie(response):
    if settings.auth_cookie_enabled and response is not None:
        response.delete_cookie(settings.auth_cookie_name, path="/api/v1/auth")


def _issue(user, session, device_label=None, platform=None, response=None):
    """Create a NEW per-device session and issue tokens bound to it."""
    refresh = secrets.token_urlsafe(48)
    sess = UserSession(
        user_id=user.id, device_label=device_label, platform=platform,
        refresh_token_hash=_hash_refresh_token(refresh),
        expires_at=_now() + timedelta(days=settings.refresh_token_expire_days),
        last_used_at=_now(),
    )
    session.add(sess)
    # Legacy mirror (pre-Phase-1 clients/tests read user-level fields).
    user.prev_refresh_token_hash = None
    user.refresh_token_hash = sess.refresh_token_hash
    user.refresh_token_expires_at = sess.expires_at
    session.add(user)
    session.flush()
    record_audit(session, user.id, "auth", "session_created", "success",
                 {"session_id": str(sess.id), "platform": platform}, commit=False)
    session.commit()
    _set_cookie(response, refresh)
    return {"access_token": create_access_token(user.id, session_id=sess.id),
            "refresh_token": refresh, "token_type": "bearer",
            "expires_in": settings.access_token_expire_minutes * 60,
            "session_id": str(sess.id)}


def _rotate(user, sess, session, response=None):
    refresh = secrets.token_urlsafe(48)
    sess.prev_refresh_token_hash = sess.refresh_token_hash
    sess.refresh_token_hash = _hash_refresh_token(refresh)
    sess.expires_at = _now() + timedelta(days=settings.refresh_token_expire_days)
    sess.last_used_at = _now()
    session.add(sess)
    user.prev_refresh_token_hash = sess.prev_refresh_token_hash
    user.refresh_token_hash = sess.refresh_token_hash
    user.refresh_token_expires_at = sess.expires_at
    session.add(user)
    session.commit()
    _set_cookie(response, refresh)
    return {"access_token": create_access_token(user.id, session_id=sess.id),
            "refresh_token": refresh, "token_type": "bearer",
            "expires_in": settings.access_token_expire_minutes * 60,
            "session_id": str(sess.id)}


@router.post("/register", status_code=201, response_model=Token)
def register(user_in: UserCreate, session: SessionDep, response: Response):
    if session.execute(select(User).where(User.email == user_in.email.lower())).scalar_one_or_none():
        raise HTTPException(400, "Invalid credentials")
    user = User(email=user_in.email.lower(),
                password_hash=password_hasher.hash(user_in.password),
                display_name=user_in.display_name, is_active=True,
                email_verified=False)
    session.add(user); session.commit(); session.refresh(user)
    return _issue(user, session, user_in.device_label, user_in.platform, response)


@router.post("/login", response_model=Token)
def login(user_in: UserLogin, session: SessionDep, response: Response):
    user = session.execute(select(User).where(User.email == user_in.email.lower())).scalar_one_or_none()
    if not user or not user.password_hash or not verify_password(user_in.password, user.password_hash):
        raise HTTPException(400, "Invalid credentials")
    return _issue(user, session, user_in.device_label, user_in.platform, response)


@router.post("/refresh", response_model=Token)
def refresh(body: RefreshIn, session: SessionDep, request: Request, response: Response):
    token = body.refresh_token or (
        request.cookies.get(settings.auth_cookie_name)
        if settings.auth_cookie_enabled else None)
    if not token:
        raise HTTPException(401, "Invalid refresh token")
    h = _hash_refresh_token(token)
    sess = session.execute(select(UserSession).where(
        UserSession.refresh_token_hash == h)).scalar_one_or_none()
    if sess is None:
        # Reuse of a rotated-out token = possible theft: revoke THAT
        # session only, other devices stay signed in.
        reused = session.execute(select(UserSession).where(
            UserSession.prev_refresh_token_hash == h)).scalar_one_or_none()
        if reused is not None and reused.revoked_at is None:
            reused.revoked_at = _now()
            reused.refresh_token_hash = None
            session.add(reused)
            record_audit(session, reused.user_id, "auth",
                         "refresh_reuse_revoked", "blocked",
                         {"session_id": str(reused.id)}, commit=False)
            session.commit()
        raise HTTPException(401, "Invalid refresh token")
    user = session.get(User, sess.user_id)
    # Legacy mirror expiry is honoured too (pre-Phase-1 records).
    legacy_exp = _aware(user.refresh_token_expires_at) if user else None
    legacy_match = bool(user and user.refresh_token_hash == h)
    if (not user or not user.is_active or sess.revoked_at is not None
            or _aware(sess.expires_at) <= _now()
            or (legacy_match and (legacy_exp is None or legacy_exp <= _now()))):
        raise HTTPException(401, "Invalid refresh token")
    return _rotate(user, sess, session, response)


def _revoke_session(session, sess, reason):
    sess.revoked_at = _now()
    sess.refresh_token_hash = None
    sess.prev_refresh_token_hash = None
    session.add(sess)
    record_audit(session, sess.user_id, "auth", "session_revoked", "success",
                 {"session_id": str(sess.id), "reason": reason}, commit=False)


@router.post("/revoke", status_code=204)
def revoke(session: SessionDep, current_user: CurrentUserDep, response: Response):
    """Log out THIS device only."""
    sid = getattr(current_user, "_session_id", None)
    sess = session.get(UserSession, sid) if sid else None
    if sess is not None and sess.revoked_at is None:
        _revoke_session(session, sess, "logout")
    current_user.refresh_token_hash = None
    current_user.prev_refresh_token_hash = None
    current_user.refresh_token_expires_at = None
    session.add(current_user); session.commit()
    _clear_cookie(response)


@router.get("/sessions")
def list_sessions(session: SessionDep, current_user: CurrentUserDep,
                  limit: int = Query(50, ge=1, le=200),
                  offset: int = Query(0, ge=0, le=100000)):
    rows = session.execute(select(UserSession).where(
        UserSession.user_id == current_user.id,
        UserSession.revoked_at.is_(None))
        .order_by(UserSession.created_at.desc()).limit(limit).offset(offset)).scalars().all()
    current = str(getattr(current_user, "_session_id", ""))
    return {"sessions": [{
        "session_id": str(r.id), "device_label": r.device_label,
        "platform": r.platform, "current": str(r.id) == current,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "last_used_at": r.last_used_at.isoformat() if r.last_used_at else None,
        "expires_at": r.expires_at.isoformat() if r.expires_at else None,
    } for r in rows]}


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_one(session_id: str, session: SessionDep, current_user: CurrentUserDep):
    try:
        sid = uuid.UUID(session_id)
    except ValueError:
        raise HTTPException(404, "Session not found")
    sess = session.execute(select(UserSession).where(
        UserSession.id == sid,
        UserSession.user_id == current_user.id)).scalar_one_or_none()
    if sess is None:
        raise HTTPException(404, "Session not found")
    if sess.revoked_at is None:
        _revoke_session(session, sess, "revoked_by_user")
        session.commit()


@router.post("/revoke-all", status_code=204)
def revoke_all(session: SessionDep, current_user: CurrentUserDep, response: Response):
    session.execute(update(UserSession).where(
        UserSession.user_id == current_user.id,
        UserSession.revoked_at.is_(None)).values(
        revoked_at=_now(), refresh_token_hash=None, prev_refresh_token_hash=None))
    record_audit(session, current_user.id, "auth", "all_sessions_revoked",
                 "success", {}, commit=False)
    current_user.refresh_token_hash = None
    current_user.prev_refresh_token_hash = None
    current_user.refresh_token_expires_at = None
    session.add(current_user); session.commit()
    _clear_cookie(response)


@router.get("/audit/verify")
def audit_verify(session: SessionDep, current_user: CurrentUserDep):
    """Tamper-evidence check over the audit hash chain."""
    return verify_chain(session)


@router.post("/google", response_model=Token)
def google_login(body: GoogleLogin, session: SessionDep, response: Response):
    """Single Google sign-in: verify ID token, upsert user, issue tokens."""
    try:
        claims = verify_google_id_token(body.id_token)
    except GoogleAuthError as exc:
        if str(exc) == "not_configured":
            raise HTTPException(503, "Google sign-in not configured")
        raise HTTPException(401, "Invalid Google credential")
    email = claims["email"].lower(); sub = claims["sub"]
    user = session.execute(select(User).where(User.google_sub == sub)).scalar_one_or_none()
    if user is None:
        # Never link by email alone (see audit 2026-12-22): existing
        # accounts link explicitly via POST /auth/google/link.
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
    return _issue(user, session, body.device_label, body.platform, response)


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
