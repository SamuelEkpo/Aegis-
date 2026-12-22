# Main AEGIS FastAPI application
import os
from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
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

# Initialize database
init_db()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

app = FastAPI(
    title="AEGIS Backend",
    version="0.1.0",
    description="AEGIS Core v0.1.0 — Multi-model conversation backend",
)

# CORS - configure for production as needed
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers with versioned prefixes
app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(devices_router, prefix="/api/v1/devices", tags=["devices"])
app.include_router(chat_router, prefix="/api/v1/assistant", tags=["assistant"])
app.include_router(agent_router, prefix="/api/v1/agent", tags=["agent"])


@app.get("/")
async def root():
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "status": "operational",
        "environment": settings.app_env,
    }


@app.get("/health")
async def health():
    return {"status": "healthy", "database": "connected"}