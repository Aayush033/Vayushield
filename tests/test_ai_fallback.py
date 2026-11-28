"""Tests for Gemini Multi-Model Fallback and Error Classification."""

import httpx
import pytest

from app.core.exceptions import ModelGenerationError
from app.services.ai.gemini_client import GeminiFallbackService
from app.services.ai.model_registry import (
    get_candidate_models,
    is_transient_error,
)


def test_candidate_models_resolution() -> None:
    """Verify configured candidate registry."""
    candidates = get_candidate_models()
    assert len(candidates) >= 2
    assert "gemini-3.8-flash" in candidates
    assert any("3.6" in m for m in candidates)


def test_is_transient_error_classification() -> None:
    """Verify correct distinction between transient and permanent errors."""
    # Transient failures (eligible for fallback)
    assert is_transient_error(TimeoutError("Request timed out"))
    assert is_transient_error(httpx.ConnectTimeout("Connect timeout"))
    assert is_transient_error(Exception("503 Service Unavailable"))
    assert is_transient_error(Exception("500 Internal Server Error"))
    assert is_transient_error(Exception("Connection reset by peer"))

    # Permanent failures (MUST NOT cascade)
    assert not is_transient_error(Exception("401 Unauthorized: Invalid API Key"))
    assert not is_transient_error(Exception("403 Forbidden: API key expired"))
    assert not is_transient_error(Exception("400 Bad Request: Invalid argument"))
    assert not is_transient_error(Exception("Response blocked by safety filters"))


@pytest.mark.asyncio
async def test_unconfigured_api_key_honest_error() -> None:
    """Verify that unconfigured API key yields an honest error instead of fake response."""
    service = GeminiFallbackService()
    service._api_key = ""  # Force unconfigured
    service._client = None
    assert not service.is_configured

    with pytest.raises(ModelGenerationError) as exc_info:
        await service.generate_content("Test prompt")

    assert "not configured" in str(exc_info.value)


@pytest.mark.asyncio
async def test_successful_generation_primary_model() -> None:
    """Verify successful generation using primary model without triggering fallback."""
    from unittest.mock import AsyncMock, MagicMock, patch

    service = GeminiFallbackService()
    service._api_key = "mock_configured_key_for_test"
    service._client = MagicMock()

    with patch.object(
        service,
        "_attempt_model_call",
        new_callable=AsyncMock,
        return_value=("Clean Air Action Plan generated successfully", "v3.8"),
    ) as mock_call:
        res = await service.generate_content("Test prompt")
        assert res.content == "Clean Air Action Plan generated successfully"
        assert res.metadata.fallback_used is False
        assert len(res.metadata.attempts) == 1
        assert res.metadata.attempts[0].status == "success"
        mock_call.assert_called_once()


@pytest.mark.asyncio
async def test_fallback_cascade_on_503_transient_error() -> None:
    """Verify that a 503 Service Unavailable triggers fallback to secondary candidate."""
    from typing import Any
    from unittest.mock import MagicMock, patch

    service = GeminiFallbackService()
    service._api_key = "mock_configured_key_for_test"
    service._client = MagicMock()

    call_counts = 0

    async def mock_attempt(
        model_id: str, prompt: str, *args: Any, **kwargs: Any
    ) -> tuple[str, str]:
        nonlocal call_counts
        call_counts += 1
        if call_counts == 1:
            raise Exception("503 Service Unavailable: High load")
        return ("Secondary model response", "v3.6")

    with patch.object(service, "_attempt_model_call", side_effect=mock_attempt):
        res = await service.generate_content("Test fallback prompt")
        assert res.content == "Secondary model response"
        assert res.metadata.fallback_used is True
        assert len(res.metadata.attempts) == 2
        assert res.metadata.attempts[0].status == "failed"
        assert res.metadata.attempts[1].status == "success"


@pytest.mark.asyncio
async def test_timeout_triggers_fallback() -> None:
    """Verify TimeoutError on primary candidate triggers fallback."""
    from typing import Any
    from unittest.mock import MagicMock, patch

    service = GeminiFallbackService()
    service._api_key = "mock_configured_key_for_test"
    service._client = MagicMock()

    call_counts = 0

    async def mock_attempt(
        model_id: str, prompt: str, *args: Any, **kwargs: Any
    ) -> tuple[str, str]:
        nonlocal call_counts
        call_counts += 1
        if call_counts == 1:
            raise TimeoutError("Deadline exceeded")
        return ("Recovered on fallback", "v3.6")

    with patch.object(service, "_attempt_model_call", side_effect=mock_attempt):
        res = await service.generate_content("Test timeout prompt")
        assert res.content == "Recovered on fallback"
        assert res.metadata.fallback_used is True


@pytest.mark.asyncio
async def test_permanent_400_terminates_fallback_immediately() -> None:
    """Verify permanent 400 Bad Request stops cascade immediately."""
    from typing import Any
    from unittest.mock import MagicMock, patch

    service = GeminiFallbackService()
    service._api_key = "mock_configured_key_for_test"
    service._client = MagicMock()

    call_counts = 0

    async def mock_attempt(
        model_id: str, prompt: str, *args: Any, **kwargs: Any
    ) -> tuple[str, str]:
        nonlocal call_counts
        call_counts += 1
        raise Exception("400 Bad Request: Invalid argument syntax")

    with patch.object(service, "_attempt_model_call", side_effect=mock_attempt):
        with pytest.raises(ModelGenerationError) as exc_info:
            await service.generate_content("Invalid argument prompt")

        # Must not cascade to second model
        assert call_counts == 1
        assert "Invalid argument syntax" in str(exc_info.value)


@pytest.mark.asyncio
async def test_safety_refusal_terminates_fallback() -> None:
    """Verify safety refusal is permanent and does not cascade."""
    from typing import Any
    from unittest.mock import MagicMock, patch

    service = GeminiFallbackService()
    service._api_key = "mock_configured_key_for_test"
    service._client = MagicMock()

    call_counts = 0

    async def mock_attempt(
        model_id: str, prompt: str, *args: Any, **kwargs: Any
    ) -> tuple[str, str]:
        nonlocal call_counts
        call_counts += 1
        raise Exception("Response blocked by safety filters: HARM_CATEGORY_DANGEROUS")

    with patch.object(service, "_attempt_model_call", side_effect=mock_attempt):
        with pytest.raises(ModelGenerationError) as exc_info:
            await service.generate_content("Safety prompt")

        assert call_counts == 1
        assert "safety filters" in str(exc_info.value)


@pytest.mark.asyncio
async def test_all_candidates_exhausted_raises_honest_error() -> None:
    """Verify that when all candidates fail with transient errors, honest error is raised."""
    from typing import Any
    from unittest.mock import MagicMock, patch

    service = GeminiFallbackService()
    service._api_key = "mock_configured_key_for_test"
    service._client = MagicMock()

    async def mock_attempt(
        model_id: str, prompt: str, *args: Any, **kwargs: Any
    ) -> tuple[str, str]:
        raise Exception("500 Internal Server Error")

    with patch.object(service, "_attempt_model_call", side_effect=mock_attempt):
        with pytest.raises(ModelGenerationError) as exc_info:
            await service.generate_content("All fail prompt")

        assert "exhausted" in str(exc_info.value).lower()
        assert len(exc_info.value.attempts) >= 2


def test_telemetry_tracker_records_attempts() -> None:
    """Verify RequestTelemetryTracker correctly records latency and attempts."""
    from app.services.ai.telemetry import RequestTelemetryTracker

    tracker = RequestTelemetryTracker(model_requested="gemini-3.8-flash")
    tracker.record_attempt("gemini-3.8-flash", 120, "failed", "503 Unavailable", "transient")
    tracker.record_attempt("gemini-3.6-flash", 85, "success")

    assert len(tracker.attempts) == 2
    assert tracker.total_latency_ms >= 1
    d = tracker.to_dict()
    assert d["model_requested"] == "gemini-3.8-flash"
    assert len(d["attempts"]) == 2


def test_fallback_service_module_alias() -> None:
    """Verify fallback_service alias module exposes GeminiFallbackService."""
    from app.services.ai.fallback_service import GeminiFallbackService as AliasService

    assert AliasService is GeminiFallbackService
