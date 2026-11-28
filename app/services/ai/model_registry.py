"""Gemini Candidate Model Registry & Error Classification."""

from dataclasses import dataclass

import httpx

from app.config import get_settings


@dataclass(frozen=True)
class ModelCandidate:
    """Specification of a Gemini model candidate."""

    model_id: str
    display_name: str
    tier: str  # "primary", "fallback_1", "fallback_2"
    description: str


# Canonical supported candidates
CANONICAL_MODELS = {
    "gemini-3.8-flash": ModelCandidate(
        model_id="gemini-3.8-flash",
        display_name="Gemini 3.8 Flash",
        tier="primary",
        description="Latest high-performance, low-latency multimodal reasoning model.",
    ),
    "gemini-3.6-flash": ModelCandidate(
        model_id="gemini-3.6-flash",
        display_name="Gemini 3.6 Flash",
        tier="fallback_1",
        description="First fallback candidate with robust reasoning capabilities.",
    ),
    "gemini-3.5-flash-lite": ModelCandidate(
        model_id="gemini-3.5-flash-lite",
        display_name="Gemini 3.5 Flash-Lite",
        tier="fallback_2",
        description="Ultra-fast, lightweight fallback for rapid turnaround.",
    ),
}


def get_candidate_models() -> list[str]:
    """Resolve ordered candidate model IDs from environment configuration."""
    settings = get_settings()
    primary = settings.gemini_primary_model.strip()
    fallbacks = settings.fallback_models

    candidates = [primary]
    for fb in fallbacks:
        if fb and fb not in candidates:
            candidates.append(fb)

    return candidates


PERMANENT_ERROR_MARKERS = (
    "api_key",
    "unauthorized",
    "unauthenticated",
    "forbidden",
    "permission_denied",
    "permission denied",
    "401",
    "403",
    "safety",
    "blocked",
    "invalid_argument",
    "invalid argument",
    "unsupported",
    "schema",
    "recitation",
    "content filter",
    "400",
)

TRANSIENT_ERROR_MARKERS = (
    "timeout",
    "timed out",
    "deadline",
    "503",
    "service unavailable",
    "unavailable",
    "500",
    "internal server error",
    "502",
    "504",
    "connection",
    "econnreset",
    "network",
    "resource_exhausted",
    "rate limit",
    "429",
)


def is_transient_error(exc: Exception) -> bool:
    """Classify whether an exception is an eligible transient upstream failure for fallback.

    Explicitly respects ModelGenerationError.is_transient when present.
    """
    if hasattr(exc, "is_transient") and isinstance(exc.is_transient, bool):
        return bool(exc.is_transient)

    if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
        return True

    err_str = str(exc).lower()

    if any(m in err_str for m in PERMANENT_ERROR_MARKERS):
        return False

    return any(m in err_str for m in TRANSIENT_ERROR_MARKERS)
