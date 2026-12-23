"""Backend platform abstraction (Phase 8).

Samuel's direction (23 Dec 2026): "Use Rizzbase for backend."
Rizzbase is the ADITH sibling company (Paul Adamu, founder); Rizzbase
Cloud is roadmap for 1 Jan 2027 and, per Samuel's recorded position,
there is no conversion timeline until Paul delivers the Flutter
SDK / backend docs / org access.

Honest implementation: Rizzbase is the *designated* backend platform
in config and the deployment plan, behind this adapter interface.
The adapter is a stub pending real docs — it invents no endpoints,
makes no network calls, and reports ``not_configured`` until real
endpoint/credentials are provided via RIZZBASE_* env vars (and even
then ``configured_unverified`` until a documented health contract
exists). Feature-flagged off by default (RIZZBASE_ENABLED=false).
The existing FastAPI backend (Railway interim) remains runnable and
is the active backend until the migration runbook gates are met.
"""
from abc import ABC, abstractmethod

from core.config import settings


class BackendNotConfigured(RuntimeError):
    pass


class BackendProvider(ABC):
    name = "abstract"

    @abstractmethod
    def status(self) -> dict:
        """Health/config status. Must never claim live without proof."""


class FastApiInterimBackend(BackendProvider):
    """The currently runnable backend: FastAPI on Railway (interim)."""
    name = "fastapi_railway_interim"

    def status(self) -> dict:
        return {"provider": self.name, "status": "active",
                "designated": False,
                "note": "Interim host until Rizzbase migration gates pass."}


class RizzbaseBackend(BackendProvider):
    """Stub adapter pending Rizzbase SDK/docs/org access from Paul.

    No endpoints are assumed. When docs arrive, implement the
    documented contract here behind the same interface; do not add
    guessed URLs or payload shapes before then.
    """
    name = "rizzbase"

    def _configured(self) -> bool:
        return bool(settings.rizzbase_enabled
                    and settings.rizzbase_base_url.strip()
                    and settings.rizzbase_project_id.strip()
                    and settings.rizzbase_api_key.strip())

    def status(self) -> dict:
        if not self._configured():
            return {
                "provider": self.name, "status": "not_configured",
                "designated": True, "enabled": bool(settings.rizzbase_enabled),
                "environment": settings.rizzbase_environment,
                "missing": [k for k, v in {
                    "RIZZBASE_ENABLED": settings.rizzbase_enabled,
                    "RIZZBASE_BASE_URL": settings.rizzbase_base_url,
                    "RIZZBASE_PROJECT_ID": settings.rizzbase_project_id,
                    "RIZZBASE_API_KEY": settings.rizzbase_api_key,
                }.items() if not v],
                "gates": ["Rizzbase SDK/backend docs from Paul Adamu",
                          "org/project access",
                          "documented health/auth contract"],
                "note": "Designated backend platform; not integrated yet. "
                        "No live Rizzbase integration is claimed.",
            }
        # Credentials present but no documented contract to verify
        # against: never report live/healthy on config alone.
        return {"provider": self.name, "status": "configured_unverified",
                "designated": True, "enabled": True,
                "environment": settings.rizzbase_environment,
                "note": "Env configured; unverified until Rizzbase docs "
                        "define a health contract and a real check passes."}

    def require_configured(self):
        if not self._configured():
            raise BackendNotConfigured(
                "Rizzbase backend is not configured (designated platform, "
                "pending SDK/docs/org access); FastAPI interim is active.")


def backend_platform_status() -> dict:
    return {
        "designated": settings.backend_platform_designated,
        "active": settings.backend_platform_active,
        "rizzbase": RizzbaseBackend().status(),
        "interim": FastApiInterimBackend().status(),
    }
