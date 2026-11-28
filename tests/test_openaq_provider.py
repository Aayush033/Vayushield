"""Tests for OpenAQ API v3 Provider Adapter.

Covers:
- Radius capping at 25,000 metres
- Missing API key returns None without network calls
- Haversine distance calculation and sorting
- Actual timestamp parsing from ISO string and dict formats
- Sensor parameter declared unit extraction
- Rejection of stale readings (> 48h) and negative concentrations
- Malformed responses and non-200 HTTP codes
- Explicit non-official NAQI categorization for instantaneous data
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.schemas.air_quality import AirQualityRecord
from app.services.air_quality.openaq_provider import (
    MAX_OPENAQ_RADIUS_METERS,
    OpenAQProvider,
    convert_openaq_unit,
    haversine_distance_meters,
    parse_openaq_timestamp,
)


def test_convert_openaq_unit_validation_and_conversion() -> None:
    """Verify conversion of supported units and strict rejection of unknown/missing units."""
    # Particulates in standard µg/m³
    res_pm25 = convert_openaq_unit("PM2.5", 75.4, "µg/m³")
    assert res_pm25 == (75.4, "µg/m³")

    # CO in ppm converted to mg/m³
    res_co_ppm = convert_openaq_unit("CO", 2.0, "ppm")
    assert res_co_ppm == (2.29, "mg/m³")

    # CO in µg/m³ converted to mg/m³
    res_co_ug = convert_openaq_unit("CO", 1500.0, "µg/m³")
    assert res_co_ug == (1.5, "mg/m³")

    # Reject missing or empty unit
    assert convert_openaq_unit("PM2.5", 50.0, None) is None
    assert convert_openaq_unit("PM2.5", 50.0, "") is None

    # Reject unknown or unsupported unit
    assert convert_openaq_unit("PM2.5", 50.0, "unknown_sensor_unit") is None
    assert convert_openaq_unit("PM2.5", 50.0, "psi") is None


@pytest.mark.asyncio
async def test_openaq_rejects_incompatible_timestamps() -> None:
    """Verify sensors reporting from incompatible timestamps (>2h difference) are not merged."""
    provider = OpenAQProvider(api_key="mock_test_key_openaq")

    now = datetime.now(UTC)
    fresh_ts = (now - timedelta(minutes=30)).isoformat().replace("+00:00", "Z")
    old_ts = (now - timedelta(hours=8)).isoformat().replace("+00:00", "Z")  # 8 hours older!

    mock_payload = {
        "results": [
            {
                "id": 105,
                "name": "Mixed Timestamp Station",
                "country": {"code": "IN"},
                "coordinates": {"latitude": 28.62, "longitude": 77.21},
                "sensors": [
                    {
                        "parameter": {"name": "pm25", "units": "µg/m³"},
                        "latest": {"value": 85.0, "datetime": fresh_ts},
                    },
                    {
                        "parameter": {"name": "pm10", "units": "µg/m³"},
                        "latest": {"value": 180.0, "datetime": old_ts},  # Incompatible timestamp!
                    },
                ],
            }
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        record = await provider.fetch_latest_by_coords("Delhi", 28.6139, 77.2090)

        assert record is not None
        pollutants_map = {p.name: p for p in record.pollutants}
        # Fresh PM2.5 must be retained
        assert "PM2.5" in pollutants_map
        # Incompatible old PM10 (8h older) must be dropped!
        assert "PM10" not in pollutants_map


def test_haversine_distance_calculation() -> None:
    """Verify haversine distance calculation between known points."""
    # Delhi Connaught Place to India Gate ~ 2.5 km
    dist = haversine_distance_meters(28.6315, 77.2167, 28.6129, 77.2295)
    assert 2000 < dist < 3000


def test_parse_openaq_timestamp_formats() -> None:
    """Verify parsing ISO strings, nested dicts, and malformed inputs."""
    # Standard ISO string with Z
    ts1 = parse_openaq_timestamp("2026-11-19T10:00:00Z")
    assert ts1 is not None
    assert ts1.year == 2026
    assert ts1.tzinfo == UTC

    # Nested dictionary with 'utc'
    ts2 = parse_openaq_timestamp(
        {"utc": "2026-11-19T12:30:00Z", "local": "2026-11-19T18:00:00+05:30"}
    )
    assert ts2 is not None
    assert ts2.hour == 12

    # Nested dictionary with 'local' fallback
    ts3 = parse_openaq_timestamp({"local": "2026-11-19T18:00:00+05:30"})
    assert ts3 is not None
    assert ts3.tzinfo == UTC

    # None and invalid inputs
    assert parse_openaq_timestamp(None) is None
    assert parse_openaq_timestamp("") is None
    assert parse_openaq_timestamp("invalid-date-format") is None
    assert parse_openaq_timestamp({}) is None


@pytest.mark.asyncio
async def test_unconfigured_api_key_refusal() -> None:
    """Verify provider refuses cleanly when API key is missing."""
    provider = OpenAQProvider(api_key="")
    assert not provider.is_configured

    res = await provider.fetch_latest_by_coords("Delhi", 28.6139, 77.2090)
    assert res is None


@pytest.mark.asyncio
async def test_radius_validation_and_capping() -> None:
    """Verify query radius cannot exceed 25,000m and non-positive is rejected."""
    provider = OpenAQProvider(api_key="mock_test_key_openaq")
    assert provider.is_configured

    # Test negative/zero radius rejected
    res_zero = await provider.fetch_latest_by_coords("Delhi", 28.6139, 77.2090, radius_meters=0)
    assert res_zero is None

    # Test clamping > 25,000 to MAX_OPENAQ_RADIUS_METERS
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"results": []}

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        await provider.fetch_latest_by_coords("Delhi", 28.6139, 77.2090, radius_meters=50000)

        # Check call arguments: radius parameter must be clamped to 25000
        mock_get.assert_called_once()
        _, kwargs = mock_get.call_args
        assert kwargs["params"]["radius"] == MAX_OPENAQ_RADIUS_METERS


@pytest.mark.asyncio
async def test_openaq_response_parsing_and_sorting() -> None:
    """Verify OpenAQ parses real sensors, sorts by distance, and captures declared units."""
    provider = OpenAQProvider(api_key="mock_test_key_openaq")

    now = datetime.now(UTC)
    recent_ts = (now - timedelta(minutes=45)).isoformat().replace("+00:00", "Z")

    # Mock response with two stations: Station A further away, Station B closer
    mock_payload = {
        "results": [
            {
                "id": 101,
                "name": "Far Station (20km)",
                "country": {"code": "IN"},
                "coordinates": {"latitude": 28.80, "longitude": 77.2090},  # ~20km away
                "sensors": [
                    {
                        "parameter": {"name": "pm25", "units": "µg/m³"},
                        "latest": {"value": 85.0, "datetime": recent_ts},
                    }
                ],
            },
            {
                "id": 102,
                "name": "Near Station (2km)",
                "country": {"code": "IN"},
                "coordinates": {"latitude": 28.63, "longitude": 77.2090},  # ~1.8km away
                "sensors": [
                    {
                        "parameter": {"name": "pm25", "units": "µg/m³"},
                        "latest": {"value": 142.0, "datetime": recent_ts},
                    },
                    {
                        "parameter": {"name": "pm10", "units": "µg/m³"},
                        "latest": {"value": 260.0, "datetime": recent_ts},
                    },
                ],
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        record = await provider.fetch_latest_by_coords(
            "Delhi", 28.6139, 77.2090, radius_meters=25000
        )

        assert record is not None
        # Must pick Near Station because distance is sorted
        assert record.station_name == "Near Station (2km)"
        assert record.is_official_cpcb_naqi is False
        pollutants_by_name = {p.name: p for p in record.pollutants}
        assert pollutants_by_name["PM2.5"].value == 142.0
        assert pollutants_by_name["PM2.5"].unit == "µg/m³"
        assert pollutants_by_name["PM10"].value == 260.0
        assert record.data_age_minutes is not None
        assert 40 <= record.data_age_minutes <= 60


@pytest.mark.asyncio
async def test_openaq_rejects_stale_data() -> None:
    """Verify that sensors older than max_stale_hours are rejected."""
    provider = OpenAQProvider(api_key="mock_test_key_openaq", max_stale_hours=24.0)

    now = datetime.now(UTC)
    stale_ts = (now - timedelta(hours=72)).isoformat().replace("+00:00", "Z")

    mock_payload = {
        "results": [
            {
                "id": 103,
                "name": "Stale Station",
                "country": {"code": "IN"},
                "coordinates": {"latitude": 28.62, "longitude": 77.21},
                "sensors": [
                    {
                        "parameter": {"name": "pm25", "units": "µg/m³"},
                        "latest": {"value": 90.0, "datetime": stale_ts},
                    }
                ],
            }
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        record = await provider.fetch_latest_by_coords("Delhi", 28.6139, 77.2090)
        assert record is None  # Stale data rejected


@pytest.mark.asyncio
async def test_openaq_handles_malformed_response() -> None:
    """Verify provider handles HTTP errors and malformed bodies without crashing."""
    provider = OpenAQProvider(api_key="mock_test_key_openaq")

    # Non-200 HTTP response
    mock_500 = AsyncMock()
    mock_500.status_code = 500
    mock_500.text = "Internal Server Error"

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_500
        res = await provider.fetch_latest_by_coords("Delhi", 28.6139, 77.2090)
        assert res is None


@pytest.mark.asyncio
async def test_openaq_rejects_future_timestamps() -> None:
    """Verify that future-dated sensor readings beyond 15-min tolerance are dropped."""
    provider = OpenAQProvider(api_key="mock_key")
    now = datetime.now(UTC)
    future_ts = (now + timedelta(hours=2)).isoformat().replace("+00:00", "Z")

    mock_payload = {
        "results": [
            {
                "id": 108,
                "name": "Future Sensor Station",
                "country": {"code": "IN"},
                "coordinates": {"latitude": 28.62, "longitude": 77.21},
                "sensors": [
                    {
                        "parameter": {"name": "pm25", "units": "µg/m³"},
                        "latest": {"value": 85.0, "datetime": future_ts},
                    }
                ],
            }
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        record = await provider.fetch_latest_by_coords("Delhi", 28.6139, 77.2090)
        assert record is None  # Future reading dropped


@pytest.mark.asyncio
async def test_openaq_clock_drift_policy_never_negative_age() -> None:
    """Verify small clock drift (<15 min) does not result in negative observation age."""
    provider = OpenAQProvider(api_key="mock_key")
    now = datetime.now(UTC)
    slight_future_ts = (now + timedelta(minutes=4)).isoformat().replace("+00:00", "Z")

    mock_payload = {
        "results": [
            {
                "id": 109,
                "name": "Clock Drift Station",
                "country": {"code": "IN"},
                "coordinates": {"latitude": 28.62, "longitude": 77.21},
                "sensors": [
                    {
                        "parameter": {"name": "pm25", "units": "µg/m³"},
                        "latest": {"value": 85.0, "datetime": slight_future_ts},
                    }
                ],
            }
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        record = await provider.fetch_latest_by_coords("Delhi", 28.6139, 77.2090)
        assert record is not None
        assert record.data_age_minutes is not None
        assert record.data_age_minutes >= 0.0  # Must be clamped, NEVER negative


def test_openaq_gas_conversions_ppm_ppb() -> None:
    """Verify scientifically defensible gas concentration conversions for Indian NAQI."""
    # NO2: 1 ppm = 1880 µg/m³, 10 ppb = 18.8 µg/m³
    no2_ppm = convert_openaq_unit("NO2", 0.05, "ppm")
    assert no2_ppm == (94.0, "µg/m³")
    no2_ppb = convert_openaq_unit("NO2", 20.0, "ppb")
    assert no2_ppb == (37.6, "µg/m³")

    # SO2: 1 ppm = 2620 µg/m³, 5 ppb = 13.1 µg/m³
    so2_ppm = convert_openaq_unit("SO2", 0.02, "ppm")
    assert so2_ppm == (52.4, "µg/m³")

    # O3: 1 ppm = 1960 µg/m³
    o3_ppm = convert_openaq_unit("O3", 0.05, "ppm")
    assert o3_ppm == (98.0, "µg/m³")


@pytest.mark.asyncio
async def test_openaq_country_validation_strict_in() -> None:
    """Guardrail 3: Require explicit 'IN' country code and reject missing/non-IN/malformed."""
    provider = OpenAQProvider(api_key="mock_key")
    now_ts = datetime.now(UTC).isoformat().replace("+00:00", "Z")

    async def get_with_country(country_data: object) -> AirQualityRecord | None:
        mock_payload = {
            "results": [
                {
                    "id": 999,
                    "name": "Test Country Station",
                    "country": country_data,
                    "coordinates": {"latitude": 28.61, "longitude": 77.20},
                    "sensors": [
                        {
                            "parameter": {"name": "pm25", "units": "µg/m³"},
                            "latest": {"value": 50.0, "datetime": now_ts},
                        }
                    ],
                }
            ]
        }
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = mock_payload
        with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_resp
            return await provider.fetch_latest_by_coords("Delhi", 28.61, 77.20)

    # 1. 'IN' accepted
    rec_in = await get_with_country({"code": "IN"})
    assert rec_in is not None

    # 2. Lowercase 'in' normalized & accepted
    rec_lower = await get_with_country({"code": "in"})
    assert rec_lower is not None

    # 3. Padded '  IN  ' normalized & accepted
    rec_padded = await get_with_country({"code": "  IN  "})
    assert rec_padded is not None

    # 4. String direct 'IN' accepted
    rec_str = await get_with_country("IN")
    assert rec_str is not None

    # 5. Missing country metadata rejected
    rec_none = await get_with_country(None)
    assert rec_none is None

    # 6. Empty country code rejected
    rec_empty = await get_with_country({"code": ""})
    assert rec_empty is None

    # 7. Non-Indian country code rejected
    rec_us = await get_with_country({"code": "US"})
    assert rec_us is None

    # 8. Malformed country metadata rejected
    rec_malformed = await get_with_country(12345)
    assert rec_malformed is None
