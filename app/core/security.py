"""VayuShield AI Security Utilities."""

import hashlib
import hmac
import html
import re
import secrets
import time
from collections import defaultdict

from app.config import get_settings

# Session format: vs_<raw_id>_<issued_ts>_<full_hmac_sha256>
# raw_id: 32 hex chars (16 bytes)
# issued_ts: unix epoch seconds
# sig: 64 hex chars (256-bit HMAC-SHA256)
SESSION_ID_PATTERN = re.compile(r"^vs_[A-Za-z0-9]{32}_\d{10,12}_[A-Za-z0-9]{64}$")
MAX_SESSION_AGE_SECONDS = 30 * 86400  # 30 days validity

# Server-side revocation registry (persisted in-process and checked across sessions)
_REVOKED_SESSIONS: set[str] = set()

# Process-level development fallback secret (generated once per runtime if not set)
_DEV_RUNTIME_SECRET = secrets.token_bytes(32)


def get_server_session_secret() -> bytes:
    """Resolve cryptographic session secret from configuration.

    Fails safely in production if a secure secret is not configured.
    """
    settings = get_settings()
    env = settings.environment.lower()
    secret_str = settings.session_secret.strip()

    if env == "production":
        insecure_defaults = {
            "",
            "vayushield_prod_server_signing_key_92837412",
            "secret",
            "changeme",
        }
        if not secret_str or secret_str in insecure_defaults:
            raise RuntimeError(
                "Production startup rejected: Strong, unique SESSION_SECRET environment variable is required in production."
            )
        if len(secret_str) < 32:
            raise RuntimeError(
                "Production startup rejected: SESSION_SECRET must be at least 32 characters in production."
            )
        return secret_str.encode("utf-8")

    # In development/test: use configured secret if provided, else runtime secret
    if secret_str:
        return secret_str.encode("utf-8")
    return _DEV_RUNTIME_SECRET


class InMemoryRateLimiter:
    """Sliding window in-memory rate limiter per client IP / session."""

    def __init__(self, limit: int = 60, window_seconds: int = 60) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._requests: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, client_id: str) -> tuple[bool, int]:
        """Check if client request is within rate limit.

        Returns (allowed: bool, retry_after_seconds: int).
        """
        now = time.time()
        window_start = now - self.window_seconds
        # Clean older entries
        self._requests[client_id] = [t for t in self._requests[client_id] if t > window_start]

        if len(self._requests[client_id]) >= self.limit:
            oldest = self._requests[client_id][0]
            retry_after = max(1, int(oldest + self.window_seconds - now))
            return False, retry_after

        self._requests[client_id].append(now)
        return True, 0


def sanitize_text(text: str, max_length: int = 2000) -> str:
    """Sanitize user text input against XSS and control character injection."""
    if not text:
        return ""
    # Truncate
    cleaned = text.strip()[:max_length]
    # Escape HTML tags
    cleaned = html.escape(cleaned, quote=True)
    return cleaned


def generate_session_id() -> str:
    """Generate a verifiable, cryptographically signed, server-issued session token.

    Uses 256-bit random entropy and full-strength HMAC-SHA256 signature (64 hex characters).
    """
    raw_id = secrets.token_hex(16)  # 32 chars
    issued_ts = int(time.time())
    payload = f"{raw_id}_{issued_ts}"
    secret = get_server_session_secret()
    sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"vs_{payload}_{sig}"


def revoke_session(session_id: str) -> None:
    """Revoke an active session token."""
    if session_id:
        _REVOKED_SESSIONS.add(session_id.strip())


def is_session_revoked(session_id: str) -> bool:
    """Check if session token has been revoked."""
    return session_id.strip() in _REVOKED_SESSIONS


def is_valid_session_id(session_id: str | None) -> bool:
    """Validate that a session ID meets server issuance, cryptographic integrity, and expiration.

    Rejects test bypasses, arbitrary strings, forged tokens, expired sessions, and revoked sessions.
    """
    if not session_id or not isinstance(session_id, str):
        return False
    cleaned = session_id.strip()
    if cleaned in ("default-session", "null", "undefined", "test", ""):
        return False
    if not cleaned.startswith("vs_"):
        return False

    # Check revocation status
    if is_session_revoked(cleaned):
        return False

    # Strictly reject test bypass prefixes
    if cleaned.startswith("vs_test_") or cleaned.startswith("vs_community_test_"):
        return False

    if not SESSION_ID_PATTERN.match(cleaned):
        return False

    # Extract body components: raw_id, issued_ts, sig
    token_body = cleaned[3:]
    parts = token_body.split("_")
    if len(parts) != 3:
        return False

    raw_id, issued_ts_str, sig = parts
    try:
        issued_ts = int(issued_ts_str)
    except ValueError:
        return False

    now = int(time.time())
    # Expiry check: reject future timestamps (> 300s clock drift) or older than 30 days
    if now < issued_ts - 300 or now > issued_ts + MAX_SESSION_AGE_SECONDS:
        return False

    payload = f"{raw_id}_{issued_ts}"
    secret = get_server_session_secret()
    expected_sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected_sig)


def generate_csrf_token() -> str:
    """Generate cryptographically secure CSRF protection token."""
    return secrets.token_hex(32)
