# Main AEGIS FastAPI application
import os
from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from core.ratelimit import RateLimitMiddleware
from core.observability import BodySizeLimitMiddleware, RequestIdMiddleware
from fastapi.security import OAuth2PasswordBearer
from typing import Generator

from core.config import settings
from db.base import Base
from db import get_session, init_db
from db.models import User, Device, Conversation, Message
from api.schemas import UserCreate, UserLogin, Token, ConversationCreate, MessageCreate
from api.deps import get_current_user
from api.auth import router as auth_router
from api.devices import router as devices_router
from api.chat import router as chat_router
from api.agent import router as agent_router
from api.tools import router as tools_router
from api.voice import router as voice_router
from api.engineering import router as engineering_router
from api.memory import router as memory_router
from api.notifications import router as notifications_router
from api.phase8 import router as observability_router
from api.phase7 import (a2a_router, agents_router, mcp_router,
                        proactive_router, sentinel_router, simulation_router)

# Initialize database
init_db()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

_prod = settings.app_env.lower() in {"production", "prod", "staging"}
app = FastAPI(
    title="AEGIS Backend",
    version=settings.app_version,
    description="AEGIS 2.0 release candidate — AI Engineering Operating System backend (FastAPI interim; Rizzbase designated, see docs/v2/22)",
    docs_url=None if _prod else "/docs",
    redoc_url=None if _prod else "/redoc",
    openapi_url=None if _prod else "/openapi.json",
)

# CORS - configure for production as needed
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)

app.add_middleware(RateLimitMiddleware)
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(RequestIdMiddleware)
# Include routers with versioned prefixes
app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(devices_router, prefix="/api/v1/devices", tags=["devices"])
app.include_router(chat_router, prefix="/api/v1/assistant", tags=["assistant"])
app.include_router(agent_router, prefix="/api/v1/agent", tags=["agent"])
app.include_router(tools_router, prefix="/api/v1/tools", tags=["tools"])
app.include_router(voice_router, prefix="/api/v1/voice", tags=["voice"])
app.include_router(engineering_router, prefix="/api/v1/engineering", tags=["engineering"])
app.include_router(memory_router, prefix="/api/v1/memory", tags=["memory"])
app.include_router(notifications_router, prefix="/api/v1/notifications", tags=["notifications"])
app.include_router(agents_router, prefix="/api/v1/agents", tags=["agents"])
app.include_router(mcp_router, prefix="/api/v1/mcp", tags=["mcp"])
app.include_router(a2a_router, prefix="/api/v1/a2a", tags=["a2a"])
app.include_router(sentinel_router, prefix="/api/v1/sentinel", tags=["sentinel"])
app.include_router(simulation_router, prefix="/api/v1/simulation", tags=["simulation"])
app.include_router(proactive_router, prefix="/api/v1/proactive", tags=["proactive"])
app.include_router(observability_router, prefix="/api/v1/observability", tags=["observability"])
@app.middleware("http")
async def security_headers(request, call_next):
    r=await call_next(request)
    r.headers["X-Content-Type-Options"]="nosniff"; r.headers["X-Frame-Options"]="DENY"
    r.headers["Referrer-Policy"]="no-referrer"
    r.headers["Content-Security-Policy"]="default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    r.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
    if _prod: r.headers["Strict-Transport-Security"]="max-age=31536000; includeSubDomains"
    return r


@app.get("/")
async def root():
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "status": "operational",
        "environment": settings.app_env,
    }


@app.get("/health")
async def health(session=Depends(get_session)):
    from sqlalchemy import text
    try:
        session.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(503, "database unavailable")
    from core.backend_provider import backend_platform_status
    return {"status": "healthy", "database": "connected",
            "version": settings.app_version,
            "backend_platform": backend_platform_status()}

def main() -> None:
    """Console entry point (aegis-backend).

    Railway (and most PaaS) injects $PORT and expects binding on 0.0.0.0;
    locally we keep the configured API_HOST/API_PORT defaults.
    """
    import uvicorn
    port = int(os.environ.get("PORT") or settings.api_port)
    host = os.environ.get("API_HOST") or ("0.0.0.0" if os.environ.get("PORT") else settings.api_host)
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
