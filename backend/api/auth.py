import secrets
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
def _issue(user, session):
    refresh=secrets.token_urlsafe(48); user.refresh_token_hash=_hash_refresh_token(refresh); session.add(user); session.commit()
    return {"access_token":create_access_token(user.id),"refresh_token":refresh,"token_type":"bearer","expires_in":settings.access_token_expire_minutes*60}
@router.post("/register", status_code=201, response_model=Token)
def register(user_in: UserCreate, session: SessionDep):
    if session.execute(select(User).where(User.email==user_in.email.lower())).scalar_one_or_none():
        raise HTTPException(400,"Invalid credentials")
    user=User(email=user_in.email.lower(),password_hash=password_hasher.hash(user_in.password),display_name=user_in.display_name,is_active=True)
    session.add(user); session.commit(); session.refresh(user); return _issue(user,session)
@router.post("/login", response_model=Token)
def login(user_in: UserLogin, session: SessionDep):
    user=session.execute(select(User).where(User.email==user_in.email.lower())).scalar_one_or_none()
    if not user or not user.password_hash or not verify_password(user_in.password,user.password_hash): raise HTTPException(400,"Invalid credentials")
    return _issue(user,session)
@router.post("/refresh", response_model=Token)
def refresh(body: RefreshIn, session: SessionDep):
    user=session.execute(select(User).where(User.refresh_token_hash==_hash_refresh_token(body.refresh_token))).scalar_one_or_none()
    if not user or not user.is_active: raise HTTPException(401,"Invalid refresh token")
    return _issue(user,session)
@router.post("/revoke", status_code=204)
def revoke(session: SessionDep, current_user: CurrentUserDep):
    current_user.refresh_token_hash=None; session.add(current_user); session.commit()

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
        # Link to an existing account only on Google-verified email.
        user = session.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None:
        user = User(email=email, password_hash=None, google_sub=sub,
                    display_name=claims.get("name"), is_active=True)
        session.add(user)
    else:
        user.google_sub = sub
        if claims.get("name") and not user.display_name:
            user.display_name = claims["name"]
    if not user.is_active:
        raise HTTPException(401, "Invalid Google credential")
    session.commit(); session.refresh(user)
    return _issue(user, session)
