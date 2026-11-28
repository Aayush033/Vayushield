"""Tests for Gemini Benchmark Script.

Covers:
- Trial count validation (> 0 required)
- Honest unconfigured reporting when GEMINI_API_KEY is missing
- Prohibiting substitution of "Verified" for missing provider version
- Model error and latency summary calculations
- Table formatting fidelity
"""

import pytest

from scripts.benchmark_gemini_models import (
    format_markdown_table,
    run_benchmark,
)


@pytest.mark.asyncio
async def test_benchmark_rejects_non_positive_trials() -> None:
    """Verify ValueError is raised if trials_count is zero or negative."""
    with pytest.raises(ValueError, match="must be greater than zero"):
        await run_benchmark(trials_count=0, timeout_seconds=5.0)

    with pytest.raises(ValueError, match="must be greater than zero"):
        await run_benchmark(trials_count=-2, timeout_seconds=5.0)


@pytest.mark.asyncio
async def test_benchmark_unconfigured_api_key_honest_report() -> None:
    """Verify that unconfigured API key returns honest unconfigured status instead of fake data."""
    # Temporarily ensure gemini_api_key is empty
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("GEMINI_API_KEY", "")
        # clear settings cache if necessary
        from app.config import get_settings

        get_settings.cache_clear()

        report = await run_benchmark(trials_count=1, timeout_seconds=5.0)
        assert report["status"] == "unconfigured"
        assert report["executed"] is False
        assert "not configured" in report["reason"]


def test_markdown_table_formatting_never_uses_verified_placeholder() -> None:
    """Verify formatting never substitutes 'Verified' for missing provider version metadata."""
    report = {
        "status": "completed",
        "executed": True,
        "primary_model": "gemini-3.8-flash",
        "fallback_models": ["gemini-3.6-flash"],
        "trials_per_model": 1,
        "timestamp_utc": "2026-11-19T18:00:00Z",
        "python_version": "3.14.8",
        "sdk_version": "google-genai==2.34.0",
        "results": [
            {
                "requested_model": "gemini-3.8-flash",
                "provider_model_version": "Not reported by provider",
                "successful_trials": 1,
                "failed_trials": 0,
                "min_latency_ms": 780,
                "median_latency_ms": 780,
                "max_latency_ms": 780,
                "sample_snippet": "AQI 320 signifies Very Poor air quality.",
                "last_error": None,
            }
        ],
    }

    table_md = format_markdown_table(report)

    # Must contain honest 'Not reported by provider' or real version
    assert "Not reported by provider" in table_md
    # Must NOT claim 'Verified' for missing provider version
    assert "| `gemini-3.8-flash` | Verified |" not in table_md
    assert "780 ms" in table_md
    assert "Operational" in table_md
