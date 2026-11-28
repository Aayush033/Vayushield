"""VayuShield AI Schemas for GenAI & Telemetry."""

from pydantic import BaseModel, Field


class ModelAttemptTelemetry(BaseModel):
    """Telemetry data captured for a single candidate model invocation."""

    model: str
    latency_ms: int
    status: str  # "success", "failed", "skipped"
    error_message: str | None = None
    error_type: str | None = None


class AIResponseMetadata(BaseModel):
    """Exact model attribution, performance, and fallback trace metadata."""

    model_requested: str
    model_used: str
    provider_version: str | None = None
    latency_ms: int
    total_latency_ms: int
    fallback_used: bool
    attempts: list[ModelAttemptTelemetry] = Field(default_factory=list)
    status: str = "success"


class AIGeneratedContent(BaseModel):
    """Container for AI-generated response text paired with verifiable telemetry."""

    content: str
    metadata: AIResponseMetadata


class AssistantChatRequest(BaseModel):
    """Payload for contextual AI assistant queries."""

    message: str = Field(min_length=1, max_length=2000)
    city: str = "Delhi"
    current_aqi: int | None = None
    context_tab: str = "air_pulse"
    language: str = "en"  # "en", "hi", "pa"
    history: list[dict[str, str]] = Field(default_factory=list)


class ActionBriefRequest(BaseModel):
    """Payload to request an AI-generated community action brief."""

    group_id: int | None = None
    group_name: str = Field(min_length=2, max_length=150)
    group_type: str = "rwa"
    city: str = "Delhi"
    locality: str = ""
    current_aqi: int | None = None
    priority_focus: list[str] = Field(default_factory=list)
    language: str = "en"
