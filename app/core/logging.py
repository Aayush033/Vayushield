"""VayuShield AI Logging Module with Sensitive Field Sanitization."""

import logging
import re
import sys

# Sensitive pattern regexes
_SECRET_PATTERNS = [
    re.compile(r"(api[_-]?key|secret|token|password|authorization)=([^\s&]+)", re.IGNORECASE),
    re.compile(r"AIza[0-9A-Za-z-_]{35}"),  # Google API key pattern
]


class SanitizingFormatter(logging.Formatter):
    """Custom logging formatter that strips API keys and credentials from log streams."""

    def format(self, record: logging.LogRecord) -> str:
        original = super().format(record)
        sanitized = original
        for pattern in _SECRET_PATTERNS:
            sanitized = pattern.sub("[REDACTED_CREDENTIAL]", sanitized)
        return sanitized


def get_logger(name: str, level: str = "INFO") -> logging.Logger:
    """Return a configured logger with sanitization."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = SanitizingFormatter(
            fmt="[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return logger
