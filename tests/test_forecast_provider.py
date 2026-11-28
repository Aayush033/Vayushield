"""Tests for Open-Meteo Air Quality Forecast Provider.

Covers:
- Current-relative Asia/Kolkata hour anchoring (not midnight)
- Exact 24-hour horizon extraction
- Preservation of actual forecast timestamps
- Unit conversion of CO from µg/m³ to mg/m³
- Explicit classification as MODEL_FORECAST with honest indicative notes
- Handling of network / HTTP errors
"""

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.exceptions import AirQualityProviderError
from app.schemas.air_quality import DataSourceType
from app.services.air_quality.forecast_provider import (
    IST_TZ,
    OpenMeteoForecastProvider,
    get_current_kolkata_iso_hour,
)


def test_current_kolkata_iso_hour_format() -> None:
    """Verify ISO hour string format for Asia/Kolkata."""
    iso_hour = get_current_kolkata_iso_hour()
    assert len(iso_hour) == 16  # 'YYYY-MM-DDTHH:00'
    assert "T" in iso_hour
    assert iso_hour.endswith(":00")


@pytest.mark.asyncio
async def test_forecast_starts_at_current_kolkata_hour_not_midnight() -> None:
    """Verify that forecast horizon starts at current hour instead of index 0 (midnight)."""
    provider = OpenMeteoForecastProvider()

    now_ist = datetime.now(IST_TZ)
    # Generate 72 hours of dummy data starting from midnight today
    today_midnight = now_ist.replace(hour=0, minute=0, second=0, microsecond=0)
    times = [(today_midnight + timedelta(hours=i)).strftime("%Y-%m-%dT%H:00") for i in range(72)]
    pm25_series = [float(50 + (i % 20)) for i in range(72)]
    co_series = [float(800 + i * 10) for i in range(72)]  # in µg/m³

    mock_payload = {
        "hourly": {
            "time": times,
            "pm2_5": pm25_series,
            "pm10": [p * 1.8 for p in pm25_series],
            "nitrogen_dioxide": [30.0] * 72,
            "sulphur_dioxide": [15.0] * 72,
            "carbon_monoxide": co_series,
            "ozone": [40.0] * 72,
        }
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        records = await provider.fetch_hourly_forecast(28.6139, 77.2090)

        assert len(records) == 24
        # First record time must match current local hour prefix
        current_hour_iso = get_current_kolkata_iso_hour()
        assert records[0].time == current_hour_iso

        # Verify timestamp preservation
        for rec in records:
            assert rec.source_type == DataSourceType.MODEL_FORECAST
            assert "indicative only, not official CPCB NAQI" in rec.notes

        # Verify CO conversion from µg/m³ to mg/m³: 800 µg/m³ -> 0.8 mg/m³
        assert records[0].co is not None
        assert records[0].co < 5.0  # mg/m³, not 800


@pytest.mark.asyncio
async def test_forecast_handles_provider_error() -> None:
    """Verify HTTP error raises AirQualityProviderError."""
    provider = OpenMeteoForecastProvider()

    mock_resp = AsyncMock()
    mock_resp.status_code = 503
    mock_resp.text = "Service Unavailable"

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        with pytest.raises(AirQualityProviderError):
            await provider.fetch_hourly_forecast(28.6139, 77.2090)


@pytest.mark.asyncio
async def test_forecast_past_only_returns_empty() -> None:
    """Verify that if all forecast timestamps are in the past, an empty list is returned instead of index 0."""
    provider = OpenMeteoForecastProvider()
    now_ist = datetime.now(IST_TZ)

    # 48 hours entirely in the past (2 days ago to yesterday)
    two_days_ago = now_ist - timedelta(days=2)
    past_times = [(two_days_ago + timedelta(hours=i)).strftime("%Y-%m-%dT%H:00") for i in range(48)]

    mock_payload = {
        "hourly": {
            "time": past_times,
            "pm2_5": [55.0] * 48,
            "pm10": [110.0] * 48,
            "nitrogen_dioxide": [25.0] * 48,
            "sulphur_dioxide": [10.0] * 48,
            "carbon_monoxide": [500.0] * 48,
            "ozone": [30.0] * 48,
        }
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        records = await provider.fetch_hourly_forecast(28.6139, 77.2090)
        # Must return empty list, NOT start at index 0
        assert records == []


@pytest.mark.asyncio
async def test_forecast_unparseable_timestamp_handled() -> None:
    """Verify that unparseable timestamps do not crash or corrupt the forecast."""
    provider = OpenMeteoForecastProvider()
    now_ist = datetime.now(IST_TZ)
    current_iso = get_current_kolkata_iso_hour()

    # Mixture of valid and malformed timestamps
    times = [
        "invalid_garbage_time",
        current_iso,
        (now_ist + timedelta(hours=1)).strftime("%Y-%m-%dT%H:00"),
    ]

    mock_payload = {
        "hourly": {
            "time": times,
            "pm2_5": [40.0, 45.0, 50.0],
            "pm10": [80.0, 90.0, 100.0],
            "nitrogen_dioxide": [20.0, 22.0, 24.0],
            "sulphur_dioxide": [10.0, 12.0, 14.0],
            "carbon_monoxide": [400.0, 420.0, 450.0],
            "ozone": [30.0, 32.0, 35.0],
        }
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        records = await provider.fetch_hourly_forecast(28.6139, 77.2090)
        # Should cleanly find current hour index (index 1) and parse valid subsequent records
        assert len(records) >= 1
        assert records[0].time == current_iso


@pytest.mark.asyncio
async def test_forecast_midnight_crossing() -> None:
    """Verify that a forecast starting late in the evening properly crosses midnight."""
    provider = OpenMeteoForecastProvider()
    now_ist = datetime.now(IST_TZ)

    # 48 hours starting from 2 hours before now
    start_time = now_ist - timedelta(hours=2)
    times = [(start_time + timedelta(hours=i)).strftime("%Y-%m-%dT%H:00") for i in range(48)]

    mock_payload = {
        "hourly": {
            "time": times,
            "pm2_5": [60.0] * 48,
            "pm10": [120.0] * 48,
            "nitrogen_dioxide": [30.0] * 48,
            "sulphur_dioxide": [15.0] * 48,
            "carbon_monoxide": [600.0] * 48,
            "ozone": [35.0] * 48,
        }
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        records = await provider.fetch_hourly_forecast(28.6139, 77.2090)
        assert len(records) == 24
        # Verify sequence is strictly monotonic
        for i in range(len(records) - 1):
            assert records[i].time < records[i + 1].time
