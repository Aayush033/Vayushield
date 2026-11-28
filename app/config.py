"""VayuShield AI Configuration Module."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Load .env if present
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Prevent google-auth hanging on GCE metadata check in non-GCP/offline environments
os.environ.setdefault("NO_GCE_CHECK", "True")


class Settings(BaseModel):
    """Application Settings Schema."""

    # Gemini API
    gemini_api_key: str = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_primary_model: str = Field(
        default_factory=lambda: os.getenv("GEMINI_PRIMARY_MODEL", "gemini-3.8-flash")
    )
    gemini_fallback_models_raw: str = Field(
        default_factory=lambda: os.getenv(
            "GEMINI_FALLBACK_MODELS", "gemini-3.6-flash,gemini-3.5-flash-lite"
        )
    )
    gemini_timeout_seconds: float = Field(
        default_factory=lambda: float(os.getenv("GEMINI_TIMEOUT_SECONDS", "12.0"))
    )

    # App Environment
    environment: str = Field(default_factory=lambda: os.getenv("ENVIRONMENT", "development"))
    session_secret: str = Field(default_factory=lambda: os.getenv("SESSION_SECRET", ""))
    allowed_origins_raw: str = Field(
        default_factory=lambda: os.getenv(
            "ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000,http://localhost:3000"
        )
    )

    def __init__(self, **values: Any) -> None:
        """Support list of strings for allowed_origins alongside raw string."""
        if "allowed_origins" in values:
            val = values.pop("allowed_origins")
            if isinstance(val, (list, set, tuple)):
                values["allowed_origins_raw"] = ",".join(str(v) for v in val)
            elif isinstance(val, str):
                values["allowed_origins_raw"] = val
        super().__init__(**values)

    host: str = Field(default_factory=lambda: os.getenv("HOST", "0.0.0.0"))
    port: int = Field(default_factory=lambda: int(os.getenv("PORT", "8000")))
    database_url: str = Field(
        default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./vayushield.db")
    )
    log_level: str = Field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    cache_ttl_seconds: int = Field(
        default_factory=lambda: int(os.getenv("CACHE_TTL_SECONDS", "900"))
    )
    request_timeout_seconds: float = Field(
        default_factory=lambda: float(os.getenv("REQUEST_TIMEOUT_SECONDS", "10.0"))
    )
    rate_limit_per_minute: int = Field(
        default_factory=lambda: int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
    )

    # External AQI Provider Keys (Optional)
    cpcb_api_key: str = Field(default_factory=lambda: os.getenv("CPCB_API_KEY", ""))
    openaq_api_key: str = Field(default_factory=lambda: os.getenv("OPENAQ_API_KEY", ""))

    @property
    def fallback_models(self) -> list[str]:
        """Parse comma-separated fallback model names."""
        parts = [m.strip() for m in self.gemini_fallback_models_raw.split(",") if m.strip()]
        return parts

    @property
    def allowed_origins(self) -> list[str]:
        """Parse comma-separated allowed CORS origins."""
        return [o.strip() for o in self.allowed_origins_raw.split(",") if o.strip()]

    def validate_production_config(self) -> None:
        """Enforce strict production startup validation rules."""
        validate_production_config(self)


def validate_production_config(settings_obj: Settings | None = None) -> None:
    """Enforce strict production startup validation rules."""
    s = settings_obj or get_settings()
    if s.environment.lower() == "production":
        insecure_defaults = {
            "",
            "vayushield_prod_server_signing_key_92837412",
            "secret",
            "changeme",
            "vayushield_reviewer_authorized_key_2026",
            "dev-insecure-session-secret-change-in-production-min-32-chars",
        }
        if not s.session_secret or s.session_secret in insecure_defaults:
            raise RuntimeError(
                "Production startup rejected: Strong, unique SESSION_SECRET environment variable is required in production."
            )
        if len(s.session_secret) < 32:
            raise RuntimeError(
                "Production startup rejected: SESSION_SECRET must be at least 32 characters in production."
            )

        # Production Origin Validation: Require explicit, valid HTTPS production origins
        dev_default_origins = {
            "http://localhost:8000",
            "http://127.0.0.1:8000",
            "http://localhost:3000",
        }
        configured_origins = s.allowed_origins
        if not configured_origins or set(configured_origins) == dev_default_origins:
            raise RuntimeError(
                "Production startup rejected: Explicit ALLOWED_ORIGINS environment variable is required in production. Default development origins cannot be used."
            )

        has_valid_https = False
        disallowed_hostnames = {"localhost", "127.0.0.1", "testserver", "0.0.0.0", "::1"}
        for origin in configured_origins:
            parts = urlsplit(origin)
            scheme = parts.scheme.lower()
            hostname = parts.hostname.lower() if parts.hostname else ""
            if not scheme or not hostname:
                raise RuntimeError(
                    f"Production startup rejected: Malformed origin '{origin}' in ALLOWED_ORIGINS."
                )
            if scheme != "https":
                raise RuntimeError(
                    f"Production startup rejected: Origin '{origin}' must use secure 'https://' scheme in production."
                )
            if (
                hostname in disallowed_hostnames
                or hostname.startswith("127.")
                or hostname.endswith(".localhost")
                or hostname.endswith(".local")
            ):
                raise RuntimeError(
                    f"Production startup rejected: Localhost or loopback origin '{origin}' is not permitted in production."
                )
            has_valid_https = True

        if not has_valid_https:
            raise RuntimeError(
                "Production startup rejected: At least one valid HTTPS origin is required in ALLOWED_ORIGINS for production."
            )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings singleton."""
    return Settings()
