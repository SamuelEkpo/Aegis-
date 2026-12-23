# Core configuration for AEGIS backend
import os
from pathlib import Path
from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = "AEGIS"
    app_env: str = "development"
    app_version: str = "2.0.0-rc1"

    # Server
    api_host: str = "127.0.0.1"
    api_port: int = 8000

    # Database (Sprint 01: SQLite; cloud: PostgreSQL + pgvector)
    database_url: str = "sqlite:///./aegis_dev.db"

    # Security
    jwt_secret: str = Field(..., env="JWT_SECRET")  # Required, no hardcoded fallback
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14

    # Provider API keys (from environment only, never committed)
    nvidia_nim_api_key: str = Field(default="", validation_alias=AliasChoices("NVIDIA_NIM_API_KEY","NVIDIA_API_KEY","NIM_API_KEY","nvidia_nim_api_key"))
    nvidia_nim_model: str = "z-ai/glm-5.3-flash"
    nvidia_nim_base_url: str = "https://integrate.api.nvidia.com/v1"
    gemini_api_key: str = Field(default="", validation_alias=AliasChoices("GEMINI_API_KEY","GOOGLE_GEMINI_API_KEY","GOOGLE_API_KEY","gemini_api_key"))
    # gemini-2.5-flash deprecated 1 Dec 2026 (404 for new keys);
    # Google routes it to gemini-3.5-flash-lite, the free-tier fallback.
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    # Gemini default: proven live 23 Dec 2026 (~1s reply) while NVIDIA
    # GLM timed out repeatedly at 180s. NVIDIA remains fallback.
    # Override with DEFAULT_MODEL_PROVIDER=nvidia_nim.
    default_model_provider: str = "gemini"
    # GLM-5.3-Flash thinking is always on and first-token latency on the
    # hosted NVIDIA endpoint regularly exceeds 30s (live timeouts +
    # circuit-open, 23 Dec 2026). 180s read budget; connect/write stay
    # short in the gateway. Override with PROVIDER_TIMEOUT_SECONDS.
    provider_timeout_seconds: float = 180.0
    # Default generation cap when caller passes none. Reasoning tokens
    # count toward max_tokens on GLM, so leave headroom over NVIDIA's
    # 1024 default or replies can be spent entirely on thinking.
    provider_max_tokens: int = 2048
    # GLM reasoning_effort defaults to "max" upstream — the main timeout
    # driver for ordinary chat. "low" keeps latency sane; set
    # NVIDIA_REASONING_EFFORT=high|max for deeper reasoning, "" to omit.
    nvidia_reasoning_effort: str = "low"
    # Phase 2 intelligence gateway
    provider_max_context_chars: int = 48000
    provider_circuit_failure_threshold: int = 3
    provider_circuit_cooldown_seconds: float = 60.0
    # Cost rates USD per 1k tokens; 0 = unconfigured, cost reported unknown
    nvidia_cost_per_1k_input_usd: float = 0.0
    nvidia_cost_per_1k_output_usd: float = 0.0
    gemini_cost_per_1k_input_usd: float = 0.0
    gemini_cost_per_1k_output_usd: float = 0.0

    # Later providers (optional, also from env)
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    xai_api_key: str = ""

    # Feature flags
    enable_agent_execution: bool = False
    enable_device_pairing: bool = False
    log_level: str = "INFO"
    # Deployed PWA origin included so Railway works out of the box;
    # override with CORS_ORIGINS when the frontend domain changes.
    cors_origins: str = "https://aegis-ebon-psi.vercel.app,http://127.0.0.1:5173,http://localhost:5173"
    authorized_root: str = ""
    rate_limit_per_minute: int = 120
    auth_rate_limit_per_minute: int = 20
    trust_proxy_headers: bool = False
    google_client_id: str = ""  # GOOGLE_CLIENT_ID (web client ID; Android uses it as serverClientId)
    approval_ttl_minutes: int = 10
    # Phase 1: httpOnly refresh cookie. OFF by default until a same-site
    # domain exists (PWA on Vercel, API on Railway = cross-site; enabling
    # now would need SameSite=None + CSRF review). When on, /auth also
    # sets the refresh token as an httpOnly cookie and /auth/refresh
    # accepts it, so the PWA can stop keeping it in localStorage.
    auth_cookie_enabled: bool = False
    auth_cookie_name: str = "aegis_refresh"
    auth_cookie_samesite: str = "lax"
    auth_cookie_secure: bool = True
    # Phase 8: designated backend platform (Samuel, 23 Dec 2026: "Use
    # Rizzbase for backend"). Rizzbase Cloud is roadmap (1 Jan 2027) and
    # no SDK/backend docs/org access have been delivered by Paul Adamu
    # yet, so this is config + adapter interface ONLY: feature-flagged
    # OFF, status not_configured, no invented endpoints. The existing
    # FastAPI backend (Railway interim) remains the runnable backend.
    backend_platform_designated: str = "rizzbase"
    backend_platform_active: str = "fastapi_railway_interim"
    rizzbase_enabled: bool = False
    rizzbase_base_url: str = ""
    rizzbase_project_id: str = ""
    rizzbase_api_key: str = ""
    rizzbase_environment: str = "development"
    max_request_body_bytes: int = 8 * 1024 * 1024

    @field_validator("nvidia_nim_api_key", "gemini_api_key", mode="before")
    @classmethod
    def _strip_provider_keys(cls, v):
        return v.strip().strip('"').strip("'") if isinstance(v, str) else v

    @field_validator("provider_timeout_seconds")
    @classmethod
    def _provider_timeout_bounds(cls, v: float) -> float:
        if not 5 <= v <= 600:
            raise ValueError("PROVIDER_TIMEOUT_SECONDS must be between 5 and 600")
        return v

    @field_validator("nvidia_reasoning_effort", mode="before")
    @classmethod
    def _reasoning_effort_valid(cls, v):
        v = (v or "").strip().lower() if isinstance(v, str) else v
        if v not in ("", "low", "high", "max"):
            raise ValueError("NVIDIA_REASONING_EFFORT must be low, high, max or empty")
        return v

    @field_validator("jwt_secret")
    @classmethod
    def _jwt_secret_min_length(cls, v: str) -> str:
        if len(v or "") < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return v

    # Derived
    @property
    def is_development(self) -> bool:
        return self.app_env == "development"


settings = Settings()