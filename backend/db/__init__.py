# Database module — session management and initialization
import os
from typing import Generator
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import Session, sessionmaker

from .base import Base

# Import all models so they are registered on Base.metadata
from . import models  # noqa: F401 (registers models on Base.metadata)

database_url = os.getenv(
    "DATABASE_URL",
    "sqlite:///./aegis_dev.db",
)

if database_url in ("sqlite://", "sqlite:///:memory:"):
    engine = create_engine(database_url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
elif database_url.startswith("sqlite"):
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
else:
    engine = create_engine(database_url, pool_pre_ping=True, pool_size=5, max_overflow=10)


def get_session() -> Generator[Session, None, None]:
    """Dependency-like generator yielding a SQLAlchemy Session."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    """Create all tables (Sprint 01: SQLite, file-backed by default).

    Idempotent: Base.metadata.create_all is safe to call multiple times;
    it does not fail if tables/indexes already exist (checkfirst=True by default).
    Never uses drop_all — that is reserved for test fixtures only.
    """
    Base.metadata.create_all(bind=engine)