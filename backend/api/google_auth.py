"""Google ID-token verification. No fake auth: tokens are verified against
Google's signing keys and the configured web client ID audience."""
import logging
from core.config import settings

logger = logging.getLogger(__name__)

# Public OAuth client ID (not a secret) baked into the PWA/Android builds.
# Kept as an accepted audience so a stale/wrong GOOGLE_CLIENT_ID env value
# on the host (e.g. the Android client ID) cannot break web sign-in.
DEFAULT_WEB_CLIENT_ID = "197397806274-kkoenbjd8cjr8ds8h394n4ilqg1f962e.apps.googleusercontent.com"


class GoogleAuthError(Exception):
    pass


def _audiences() -> list[str]:
    configured = (settings.google_client_id or "").strip().strip('"').strip("'")
    out = []
    for aud in (configured, DEFAULT_WEB_CLIENT_ID):
        if aud and aud not in out:
            out.append(aud)
    return out


def verify_google_id_token(id_token: str) -> dict:
    audiences = _audiences()
    if not audiences:
        raise GoogleAuthError("not_configured")
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token as google_id_token
    except Exception as exc:
        raise GoogleAuthError("invalid") from exc
    claims = None
    last_exc = None
    for aud in audiences:
        try:
            claims = google_id_token.verify_oauth2_token(
                id_token, google_requests.Request(), aud,
                clock_skew_in_seconds=60)
            break
        except Exception as exc:  # wrong audience / expired / bad signature
            last_exc = exc
    if claims is None:
        logger.warning("Google ID token verification failed: %s",
                       type(last_exc).__name__ if last_exc else "unknown")
        raise GoogleAuthError("invalid") from last_exc
    if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise GoogleAuthError("invalid")
    verified = claims.get("email_verified")
    if not claims.get("sub") or not claims.get("email") or verified not in (True, "true"):
        raise GoogleAuthError("invalid")
    return claims
