# Database module — session management and initialization
import os
from typing import Generator
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import Session, sessionmaker

from .base import Base

# Import all models so they are registered on Base.metadata
from . import models  # noqa: F401 (registers models on Base.metadata)

def normalize_database_url(url: str) -> str:
    """Railway/Heroku-style URLs use postgres:// or postgresql://, which
    SQLAlchemy maps to the psycopg2 dialect. We ship psycopg 3, so rewrite
    to the explicit psycopg dialect. Other URLs pass through unchanged."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


database_url = normalize_database_url(os.getenv(
    "DATABASE_URL",
    "sqlite:///./aegis_dev.db",
))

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
    """Provision schema. Production/staging: Alembic `upgrade head` is the
    source of truth (no create_all drift). Dev/test: create_all convenience.
    Never drop_all (test fixtures only)."""
    env = os.environ.get("APP_ENV", "development").lower()
    if env in {"production", "prod", "staging"}:
        from pathlib import Path
        from alembic import command
        from alembic.config import Config
        backend_dir = Path(__file__).resolve().parent.parent
        cfg = Config(str(backend_dir / "alembic.ini"))
        cfg.set_main_option("script_location", str(backend_dir / "migrations"))
        # Escape % so configparser interpolation cannot corrupt passwords.
        cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
        command.upgrade(cfg, "head")
    else:
        Base.metadata.create_all(bind=engine)
