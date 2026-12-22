"""Google ID-token verification. No fake auth: tokens are verified against
Google's signing keys and the configured web client ID audience."""
from core.config import settings

class GoogleAuthError(Exception):
    pass

def verify_google_id_token(id_token: str) -> dict:
    if not settings.google_client_id:
        raise GoogleAuthError("not_configured")
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token as google_id_token
        claims = google_id_token.verify_oauth2_token(
            id_token, google_requests.Request(), settings.google_client_id)
    except Exception as exc:
        raise GoogleAuthError("invalid") from exc
    if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise GoogleAuthError("invalid")
    if not claims.get("sub") or not claims.get("email") or claims.get("email_verified") is not True:
        raise GoogleAuthError("invalid")
    return claims
