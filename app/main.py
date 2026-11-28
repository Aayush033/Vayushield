"""VayuShield AI Main Application Entrypoint."""

import hmac
import time
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import api_router
from app.config import get_settings
from app.core.exceptions import VayuShieldException
from app.core.logging import get_logger
from app.core.security import InMemoryRateLimiter
from app.db.database import init_db
from app.services.ai.gemini_client import GeminiFallbackService
from app.services.ai.model_registry import get_candidate_models

logger = get_logger("vayushield.main")
settings = get_settings()
rate_limiter = InMemoryRateLimiter(limit=settings.rate_limit_per_minute, window_seconds=60)
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application startup and shutdown lifecycle management."""
    # Fail safely if production environment has insecure or missing secrets
    settings.validate_production_config()
    logger.info("Initializing VayuShield AI database...")
    init_db()
    ai = GeminiFallbackService()
    logger.info(
        f"GenAI Status: Configured={ai.is_configured}, Primary={settings.gemini_primary_model}, Fallbacks={settings.fallback_models}"
    )
    yield
    logger.info("VayuShield AI application shutting down...")
    from app.db.database import engine

    engine.dispose()


app = FastAPI(
    title="VayuShield AI",
    description="Winter Smog and Air-Pollution Intelligence Platform",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS: Specific allowed origins and enumerated headers
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "X-CSRF-Token",
        "X-Session-ID",
        "Accept",
        "Origin",
        "X-Requested-With",
    ],
)


def _validate_origin(origin: str, host: str | None, allowed_origins: list[str]) -> bool:
    """Validate request origin using strict exact scheme, hostname, and port matching.

    In production: Only explicitly configured allowed_origins or verified cloud deployment domains are permitted.
    Arbitrary request Host headers are NOT trusted as a replacement for allowed_origins.
    """
    try:
        parts = urlsplit(origin)
        scheme = parts.scheme.lower()
        netloc = parts.netloc.lower()
        hostname = parts.hostname.lower() if parts.hostname else ""

        if not scheme or not netloc or not hostname:
            return False

        if scheme not in ("http", "https"):
            return False

        # Exact match against configured allowed origins
        for ao in allowed_origins:
            if ao.strip() == "*":
                return True
            ao_parts = urlsplit(ao)
            if ao_parts.scheme.lower() == scheme and ao_parts.netloc.lower() == netloc:
                return True

        # Allow verified AWS ECS Express, App Runner, or Render cloud domains on HTTPS
        if scheme == "https" and (
            hostname.endswith(".on.aws")
            or hostname.endswith(".amazonaws.com")
            or hostname.endswith(".onrender.com")
        ):
            return True

        is_prod = settings.environment.lower() == "production"
        # In production mode: strictly require explicit allowed_origins; do not trust arbitrary request Host
        if is_prod:
            return False

        # In development/test mode: allow loopback or testserver origins
        if hostname in ("localhost", "127.0.0.1", "testserver") and scheme in ("http", "https"):
            return True

        return False
    except Exception:
        return False


def _validate_csrf(request: Request) -> bool:
    """Validate CSRF token for cookie-authenticated browser state mutations."""
    csrf_header = request.headers.get("x-csrf-token")
    csrf_cookie = request.cookies.get("vayushield_csrf")
    if not csrf_header or not csrf_cookie:
        return False
    return hmac.compare_digest(csrf_header, csrf_cookie)


@app.middleware("http")
async def security_and_rate_limit_middleware(
    request: Request, call_next: Callable[[Request], Any]
) -> Response:
    """Security headers, request latency tracking, CSRF/origin protection, and rate limiting."""
    start_time = time.perf_counter()
    client_ip = request.client.host if request.client else "127.0.0.1"

    if request.url.path.startswith("/api"):
        # 1. Rate limiting on API routes
        allowed, retry_after = rate_limiter.is_allowed(client_ip)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": f"Rate limit exceeded. Please wait {retry_after} seconds."},
                headers={"Retry-After": str(retry_after)},
            )

        # 2. Origin validation on mutations (POST, PUT, PATCH, DELETE)
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("origin")
            session_cookie = request.cookies.get("vayushield_session")
            host = request.headers.get("host")

            # Purely mathematical deterministic calculation endpoints without state mutation
            stateless_endpoints = {
                "/api/impact/calculate",
                "/api/household/cadr-analysis",
            }

            if origin:
                if not _validate_origin(origin, host, settings.allowed_origins):
                    logger.warning(f"Rejected mutation with untrusted origin: {origin}")
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "Forbidden: Untrusted request origin."},
                    )
            elif session_cookie and request.url.path not in stateless_endpoints:
                # Do not silently bypass origin checks when Origin is missing for cookie-authenticated mutations
                referer = request.headers.get("referer")
                if referer:
                    ref_parts = urlsplit(referer)
                    ref_origin = f"{ref_parts.scheme}://{ref_parts.netloc}"
                    if not _validate_origin(ref_origin, host, settings.allowed_origins):
                        logger.warning(f"Rejected mutation with untrusted referer: {referer}")
                        return JSONResponse(
                            status_code=403,
                            content={"detail": "Forbidden: Untrusted request referer."},
                        )
                else:
                    logger.warning(
                        "Rejected cookie-authenticated mutation missing both Origin and Referer"
                    )
                    return JSONResponse(
                        status_code=403,
                        content={
                            "detail": "Forbidden: Missing Origin/Referer on cookie-authenticated request."
                        },
                    )

            # 3. CSRF token check for cookie-authenticated mutation requests (NO bypass when X-Session-ID exists!)
            if session_cookie and request.url.path not in stateless_endpoints:
                if not _validate_csrf(request):
                    logger.warning(
                        "Rejected cookie-authenticated mutation with missing or invalid CSRF token"
                    )
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "Forbidden: CSRF validation failed."},
                    )

    response = await call_next(request)

    # Security Headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

    process_time = max(1, int((time.perf_counter() - start_time) * 1000))
    response.headers["X-Process-Time-Ms"] = str(process_time)
    return cast(Response, response)


# Include API Routers
app.include_router(api_router)


# Session Token Generation
@app.get("/api/session")
def get_session_token(response: Response) -> dict[str, str]:
    """Issue a verifiable, cryptographically signed server-generated session token."""
    from app.core.security import (
        MAX_SESSION_AGE_SECONDS,
        generate_csrf_token,
        generate_session_id,
    )

    sid = generate_session_id()
    csrf_token = generate_csrf_token()
    is_prod = settings.environment.lower() == "production"

    response.set_cookie(
        key="vayushield_session",
        value=sid,
        max_age=MAX_SESSION_AGE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=is_prod,
        path="/",
    )
    response.set_cookie(
        key="vayushield_csrf",
        value=csrf_token,
        max_age=MAX_SESSION_AGE_SECONDS,
        httponly=False,
        samesite="lax",
        secure=is_prod,
        path="/",
    )
    return {
        "csrf_token": csrf_token,
        "session_active": "true",
        "created_at": datetime.now(UTC).isoformat(),
        "expires_in_seconds": str(MAX_SESSION_AGE_SECONDS),
    }


@app.post("/api/session/revoke")
def revoke_session_token(request: Request, response: Response) -> dict[str, str]:
    """Revoke an active session token and clear cookies."""
    from app.core.security import revoke_session

    sid = request.cookies.get("vayushield_session") or request.headers.get("X-Session-ID")
    if sid:
        revoke_session(sid)

    response.delete_cookie("vayushield_session", path="/")
    response.delete_cookie("vayushield_csrf", path="/")
    return {"status": "revoked"}


# Genuine Liveness & Readiness Probes
@app.get("/livez")
def liveness_probe() -> dict[str, str]:
    """Check process vitality."""
    return {"status": "alive"}


@app.get("/healthz", include_in_schema=False)
def healthz_probe() -> dict[str, str]:
    """Standard Kubernetes/container health check alias."""
    return {"status": "alive"}


@app.get("/readyz")
def readiness_probe() -> Response:
    """Check availability of critical runtime dependencies (database connectivity)."""
    from sqlalchemy import text

    from app.db.database import SessionLocal

    db_ready = False
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
            db_ready = True
    except Exception as exc:
        logger.error(f"Readiness check failed: Database unreachable: {exc}")

    if not db_ready:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "unavailable"},
        )
    return JSONResponse(
        status_code=200,
        content={"status": "ready", "database": "connected"},
    )


# Health check
@app.get("/health")
def health_check() -> dict[str, object]:
    """Return application operational status and configured AI models."""
    ai = GeminiFallbackService()
    return {
        "status": "healthy",
        "app": "VayuShield AI",
        "version": "1.0.0",
        "environment": settings.environment,
        "ai_service": {
            "configured": ai.is_configured,
            "primary_model": settings.gemini_primary_model,
            "fallback_models": settings.fallback_models,
            "active_candidates": get_candidate_models(),
        },
        "database": settings.database_url.split("///")[0]
        if "///" in settings.database_url
        else "configured",
        "timestamp_utc": datetime.now(UTC).isoformat(),
    }


# Static Files Mount
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    """Serve the primary Single Page Application interface."""
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise VayuShieldException("Frontend index.html is missing.")
    return FileResponse(index_file)
