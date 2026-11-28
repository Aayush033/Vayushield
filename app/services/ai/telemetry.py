"""VayuShield AI Telemetry helper module for model latency & fallback metrics."""

import time
from dataclasses import dataclass, field
from typing import Any

from app.schemas.ai import ModelAttemptTelemetry


@dataclass
class RequestTelemetryTracker:
    """Tracks latency and attempts across multi-model executions."""

    model_requested: str
    start_time: float = field(default_factory=time.perf_counter)
    attempts: list[ModelAttemptTelemetry] = field(default_factory=list)

    def record_attempt(
        self,
        model: str,
        latency_ms: int,
        status: str,
        error_message: str | None = None,
        error_type: str | None = None,
    ) -> None:
        """Record an attempt for a candidate model."""
        self.attempts.append(
            ModelAttemptTelemetry(
                model=model,
                latency_ms=latency_ms,
                status=status,
                error_message=error_message,
                error_type=error_type,
            )
        )

    @property
    def total_latency_ms(self) -> int:
        """Total wall-clock duration in milliseconds."""
        return max(1, int((time.perf_counter() - self.start_time) * 1000))

    def to_dict(self) -> dict[str, Any]:
        """Convert tracker status to dictionary representation."""
        return {
            "model_requested": self.model_requested,
            "total_latency_ms": self.total_latency_ms,
            "attempts": [a.model_dump() for a in self.attempts],
        }
