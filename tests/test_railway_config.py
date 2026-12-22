"""Railway deployment wiring: pyproject, PORT binding, Postgres URL
normalisation, CORS default, and VITE_API_BASE documentation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_pyproject_railway_ready():
    text = (ROOT / "backend/pyproject.toml").read_text()
    assert 'build-backend = "setuptools.build_meta"' in text
    assert 'requires-python = ">=3.12"' in text
    assert "psycopg[binary]==" in text  # Postgres driver for Railway
    # google.auth.transport.requests needs requests, which google-auth
    # only provides via its [requests] extra; without the pin Google
    # sign-in fails verification in production.
    assert "requests==" in text
    assert 'testpaths = ["../tests"]' in text


def test_google_auth_transport_importable():
    from google.auth.transport import requests as google_requests

    assert google_requests.Request is not None


def test_railway_toml_start_and_healthcheck():
    text = (ROOT / "backend/railway.toml").read_text()
    assert "uvicorn app.main:app --host 0.0.0.0 --port $PORT" in text
    assert 'healthcheckPath = "/health"' in text
    assert (ROOT / "backend/app/__init__.py").exists()


def test_database_url_normalisation():
    from db import normalize_database_url

    assert normalize_database_url("postgres://u:p@h:5432/db") == \
        "postgresql+psycopg://u:p@h:5432/db"
    assert normalize_database_url("postgresql://u:p@h/db") == \
        "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("postgresql+psycopg://u:p@h/db") == \
        "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("sqlite:///./aegis_dev.db") == \
        "sqlite:///./aegis_dev.db"


def test_main_binds_railway_port_and_cors_default():
    main = (ROOT / "backend/app/main.py").read_text()
    assert 'os.environ.get("PORT")' in main
    assert "0.0.0.0" in main
    config = (ROOT / "backend/core/config.py").read_text()
    assert "https://aegis-ebon-psi.vercel.app" in config


def test_vite_api_base_documented_for_railway():
    env = (ROOT / "frontend/.env.example").read_text()
    assert "VITE_API_BASE=https://" in env
    assert "up.railway.app" in env
    readme = (ROOT / "frontend/README.md").read_text()
    assert "VITE_API_BASE" in readme and "Railway" in readme
