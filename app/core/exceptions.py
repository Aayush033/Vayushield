"""VayuShield AI Core Exceptions Module."""

from typing import Any


class VayuShieldException(Exception):
    """Base exception for all VayuShield AI application errors."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class AirQualityProviderError(VayuShieldException):
    """Raised when an external air quality data provider fails."""

    def __init__(
        self,
        provider: str,
        message: str,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(f"Provider '{provider}' error: {message}", details)
        self.provider = provider
        self.status_code = status_code


class ModelGenerationError(VayuShieldException):
    """Raised when GenAI model execution fails across all available candidates."""

    def __init__(
        self,
        message: str,
        attempts: list[dict[str, Any]] | None = None,
        is_transient: bool = False,
    ) -> None:
        super().__init__(message, {"attempts": attempts or [], "is_transient": is_transient})
        self.attempts = attempts or []
        self.is_transient = is_transient


class RateLimitExceededError(VayuShieldException):
    """Raised when rate limits are exceeded."""

    def __init__(self, retry_after: int = 60) -> None:
        super().__init__(f"Rate limit exceeded. Try again in {retry_after} seconds.")
        self.retry_after = retry_after


class ResourceNotFoundError(VayuShieldException):
    """Raised when a requested resource is not found."""

    def __init__(self, resource_type: str, identifier: str) -> None:
        super().__init__(f"{resource_type} with id '{identifier}' not found.")
        self.resource_type = resource_type
        self.identifier = identifier


class ValidationError(VayuShieldException):
    """Raised when input validation fails."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message, {"field": field})
        self.field = field
