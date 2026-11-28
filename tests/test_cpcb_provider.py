"""Tests for CPCB and Open Government Data (data.gov.in) Provider Adapter.

Covers:
- Unconfigured API key returns None
- CPCB timestamp parsing (IST conversion to UTC)
- Strict station-level grouping (never blending pollutants from different stations)
- Physical bounds validation (rejecting negative and abnormal sensor spikes)
- CPCB completeness evaluation (official NAQI requires >=3 pollutants including particulate)
- Malformed and empty response handling
"""

from datetime import UTC
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.air_quality.cpcb_provider import (
    CPCBProvider,
    parse_cpcb_timestamp,
)


def test_parse_cpcb_timestamp_ist_to_utc() -> None:
    """Verify CPCB timestamp formats are correctly parsed from IST to UTC."""
    # 18:30 IST is 13:00 UTC
    dt1 = parse_cpcb_timestamp("19-11-2026 18:30:00")
    assert dt1 is not None
    assert dt1.hour == 13
    assert dt1.minute == 0
    assert dt1.tzinfo == UTC

    # ISO format in IST
    dt2 = parse_cpcb_timestamp("2026-11-19 12:00:00")
    assert dt2 is not None
    assert dt2.hour == 6
    assert dt2.minute == 30

    # Malformed / empty
    assert parse_cpcb_timestamp(None) is None
    assert parse_cpcb_timestamp("") is None
    assert parse_cpcb_timestamp("unparseable timestamp") is None


@pytest.mark.asyncio
async def test_cpcb_unconfigured_refusal() -> None:
    """Verify CPCB provider refuses when no API key is supplied."""
    provider = CPCBProvider(api_key="")
    assert not provider.is_configured

    res = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
    assert res is None


@pytest.mark.asyncio
async def test_cpcb_station_grouping_no_blending() -> None:
    """Verify that records from different monitoring stations are NEVER combined."""
    provider = CPCBProvider(api_key="mock_data_gov_in_key")

    # Dynamic recent timestamp in IST (1 hour ago)
    from datetime import timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    from datetime import datetime as dt_cls

    now_ist = dt_cls.now(ist_tz)
    recent_ist_str = (now_ist - timedelta(hours=1)).strftime("%d-%m-%Y %H:%M:%S")

    # Multi-station fixture:
    # Station A has PM2.5 (180) and PM10 (310) and NO2 (65) -> Complete 3 pollutants with 24h averaging metadata
    # Station B has SO2 (45) and CO (1.8) -> Missing particulate
    mock_payload = {
        "records": [
            {
                "country": "India",
                "state": "Delhi",
                "city": "Delhi",
                "station": "Anand Vihar, Delhi - DPCC",
                "last_update": recent_ist_str,
                "pollutant_id": "PM2.5",
                "pollutant_avg": "180.0",
                "pollutant_min": "95.0",
                "pollutant_max": "240.0",
                "pollutant_unit": "ug/m3",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "country": "India",
                "state": "Delhi",
                "city": "Delhi",
                "station": "Anand Vihar, Delhi - DPCC",
                "last_update": recent_ist_str,
                "pollutant_id": "PM10",
                "pollutant_avg": "310.0",
                "pollutant_min": "160.0",
                "pollutant_max": "420.0",
                "pollutant_unit": "ug/m3",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "country": "India",
                "state": "Delhi",
                "city": "Delhi",
                "station": "Anand Vihar, Delhi - DPCC",
                "last_update": recent_ist_str,
                "pollutant_id": "NO2",
                "pollutant_avg": "65.0",
                "pollutant_min": "35.0",
                "pollutant_max": "90.0",
                "pollutant_unit": "ug/m3",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "country": "India",
                "state": "Delhi",
                "city": "Delhi",
                "station": "ITO, Delhi - DPCC",
                "last_update": recent_ist_str,
                "pollutant_id": "SO2",
                "pollutant_avg": "45.0",
                "pollutant_unit": "ug/m3",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "country": "India",
                "state": "Delhi",
                "city": "Delhi",
                "station": "ITO, Delhi - DPCC",
                "last_update": recent_ist_str,
                "pollutant_id": "CO",
                "pollutant_avg": "1.8",
                "pollutant_unit": "mg/m3",
                "averaging_period": "8 Hours",
                "hours_available": 8.0,
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)

        assert rec is not None
        # Best station selected should be Anand Vihar (has 3 valid pollutants including PM)
        assert rec.station_name == "Anand Vihar, Delhi - DPCC"
        names = {p.name for p in rec.pollutants}
        assert "PM2.5" in names
        assert "PM10" in names
        assert "NO2" in names
        # Crucial check: SO2 and CO from ITO must NOT be blended into Anand Vihar!
        assert "SO2" not in names
        assert "CO" not in names
        assert rec.is_official_cpcb_naqi is True


@pytest.mark.asyncio
async def test_cpcb_rejects_abnormal_and_negative_bounds() -> None:
    """Verify physical bounds validation drops corrupt or negative sensor values."""
    provider = CPCBProvider(api_key="mock_data_gov_in_key")

    mock_payload = {
        "records": [
            {
                "station": "RK Puram, Delhi - DPCC",
                "last_update": "19-11-2026 16:00:00",
                "pollutant_id": "PM2.5",
                "pollutant_avg": "-42.5",  # Negative concentration: invalid!
            },
            {
                "station": "RK Puram, Delhi - DPCC",
                "last_update": "19-11-2026 16:00:00",
                "pollutant_id": "PM10",
                "pollutant_avg": "9999.0",  # Unphysical spike: invalid!
            },
            {
                "station": "RK Puram, Delhi - DPCC",
                "last_update": "19-11-2026 16:00:00",
                "pollutant_id": "NO2",
                "pollutant_avg": "48.0",  # Valid
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)

        assert rec is not None
        assert rec.station_name == "RK Puram, Delhi - DPCC"
        # Invalid PM2.5 and PM10 should be rejected
        names = {p.name for p in rec.pollutants}
        assert "PM2.5" not in names
        assert "PM10" not in names
        assert "NO2" in names
        # Because particulate is missing, official CPCB NAQI must be False
        assert rec.is_official_cpcb_naqi is False


@pytest.mark.asyncio
async def test_cpcb_unparseable_timestamp_never_replaces_with_now() -> None:
    """Verify that records with unparseable timestamps are dropped rather than faked with now()."""
    provider = CPCBProvider(api_key="mock_data_gov_in_key")

    mock_payload = {
        "records": [
            {
                "station": "Pusa, Delhi - DPCC",
                "last_update": "invalid-unparseable-timestamp",
                "pollutant_id": "PM2.5",
                "pollutant_avg": "120.0",
            }
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert rec is None


@pytest.mark.asyncio
async def test_cpcb_unverified_averaging_not_official_naqi() -> None:
    """Verify that records without verified 24h averaging metadata do not declare official NAQI."""
    provider = CPCBProvider(api_key="mock_data_gov_in_key")

    from datetime import datetime as dt_cls
    from datetime import timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    recent_ist_str = (dt_cls.now(ist_tz) - timedelta(hours=1)).strftime("%d-%m-%Y %H:%M:%S")

    # Has 3 pollutants but NO 24h averaging metadata (instantaneous hourly telemetry only)
    mock_payload = {
        "records": [
            {
                "station": "Mandir Marg, Delhi - DPCC",
                "last_update": recent_ist_str,
                "pollutant_id": "PM2.5",
                "pollutant_avg": "110.0",
                "averaging_period": "1 Hour",  # Not 24 Hours!
            },
            {
                "station": "Mandir Marg, Delhi - DPCC",
                "last_update": recent_ist_str,
                "pollutant_id": "PM10",
                "pollutant_avg": "210.0",
                "averaging_period": "1 Hour",
            },
            {
                "station": "Mandir Marg, Delhi - DPCC",
                "last_update": recent_ist_str,
                "pollutant_id": "NO2",
                "pollutant_avg": "45.0",
                "averaging_period": "1 Hour",
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert rec is not None
        assert rec.is_official_cpcb_naqi is False


def test_parse_cpcb_timestamp_utc_ending_in_z() -> None:
    """Verify UTC timestamps ending in Z preserve UTC without IST double-shift."""
    dt = parse_cpcb_timestamp("2026-11-20T10:00:00Z")
    assert dt is not None
    assert dt.hour == 10
    assert dt.minute == 0
    assert dt.tzinfo == UTC


def test_parse_cpcb_timestamp_future_dated_rejected() -> None:
    """Verify timestamps beyond 15-minute clock drift tolerance return None."""
    from datetime import datetime, timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    # Native CPCB string format is in IST
    future_ist_ts = (datetime.now(ist_tz) + timedelta(hours=2)).strftime("%d-%m-%Y %H:%M:%S")
    assert parse_cpcb_timestamp(future_ist_ts) is None

    # Explicit ISO UTC string
    future_utc_ts = (datetime.now(UTC) + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert parse_cpcb_timestamp(future_utc_ts) is None


@pytest.mark.asyncio
async def test_cpcb_mixed_averaging_periods_rejects_official_naqi() -> None:
    """Regulatory Verification: Mixed averaging (PM2.5 24h, PM10 1h, NO2 1h) must NOT produce official NAQI."""
    provider = CPCBProvider(api_key="mock_key")
    from datetime import datetime as dt_cls
    from datetime import timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    recent_ist_str = (dt_cls.now(ist_tz) - timedelta(hours=1)).strftime("%d-%m-%Y %H:%M:%S")

    mock_payload = {
        "records": [
            {
                "station": "Mixed Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM2.5",
                "pollutant_avg": "120.0",
                "pollutant_min": "80.0",
                "pollutant_max": "160.0",
                "averaging_period": "24 Hours",  # 24h
            },
            {
                "station": "Mixed Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM10",
                "pollutant_avg": "250.0",
                "averaging_period": "1-hour",  # 1h non-compliant!
            },
            {
                "station": "Mixed Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "NO2",
                "pollutant_avg": "55.0",
                "averaging_period": "instantaneous",  # non-compliant!
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert rec is not None
        # Must strictly reject official NAQI because only 1 parameter has 24h averaging
        assert rec.is_official_cpcb_naqi is False
        assert rec.naqi_status != "official_cpcb_naqi"


@pytest.mark.asyncio
async def test_cpcb_insufficient_hours_coverage_rejects_official_naqi() -> None:
    """Verify that records with <16 hours coverage cannot produce official NAQI."""
    provider = CPCBProvider(api_key="mock_key")
    from datetime import datetime as dt_cls
    from datetime import timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    recent_ist_str = (dt_cls.now(ist_tz) - timedelta(hours=1)).strftime("%d-%m-%Y %H:%M:%S")

    mock_payload = {
        "records": [
            {
                "station": "Low Coverage Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM2.5",
                "pollutant_avg": "90.0",
                "averaging_period": "24 Hours",
                "hours_available": "10.0",  # < 16h
            },
            {
                "station": "Low Coverage Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM10",
                "pollutant_avg": "180.0",
                "averaging_period": "24 Hours",
                "hours_available": "10.0",
            },
            {
                "station": "Low Coverage Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "NO2",
                "pollutant_avg": "40.0",
                "averaging_period": "24 Hours",
                "hours_available": "10.0",
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert rec is not None
        assert rec.is_official_cpcb_naqi is False


@pytest.mark.asyncio
async def test_cpcb_co_o3_requires_8h_averaging_period() -> None:
    """Verify that CO and O3 require 8h averaging and reject 24h as official NAQI contributors."""
    provider = CPCBProvider(api_key="mock_key")
    from datetime import datetime as dt_cls
    from datetime import timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    recent_ist_str = (dt_cls.now(ist_tz) - timedelta(hours=1)).strftime("%d-%m-%Y %H:%M:%S")

    # CO and O3 given with 24 Hours instead of 8 Hours
    mock_payload = {
        "records": [
            {
                "station": "Test Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM2.5",
                "pollutant_avg": "90.0",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "station": "Test Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "CO",
                "pollutant_avg": "2.0",
                "averaging_period": "24 Hours",  # Invalid for CO!
                "hours_available": 24.0,
            },
            {
                "station": "Test Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "O3",
                "pollutant_avg": "50.0",
                "averaging_period": "24 Hours",  # Invalid for O3!
                "hours_available": 24.0,
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert rec is not None
        # Since CO and O3 had 24h averaging instead of 8h, they are disqualified from official NAQI calculation.
        # Only PM2.5 remains, which is <3 pollutants, so official NAQI must be rejected.
        assert rec.is_official_cpcb_naqi is False


@pytest.mark.asyncio
async def test_cpcb_unit_conversions_and_rejections() -> None:
    """Verify that CO ppm converts to mg/m³, NO2 ppb converts to µg/m³, and particulate ppm is rejected."""
    provider = CPCBProvider(api_key="mock_key")
    from datetime import datetime as dt_cls
    from datetime import timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    recent_ist_str = (dt_cls.now(ist_tz) - timedelta(hours=1)).strftime("%d-%m-%Y %H:%M:%S")

    mock_payload = {
        "records": [
            {
                "station": "Unit Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM2.5",
                "pollutant_avg": "75.0",
                "pollutant_unit": "ug/m3",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "station": "Unit Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "CO",
                "pollutant_avg": "2.0",
                "pollutant_unit": "ppm",  # 2.0 ppm * 1.1456 ≈ 2.29 mg/m³
                "averaging_period": "8 Hours",
                "hours_available": 8.0,
            },
            {
                "station": "Unit Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "NO2",
                "pollutant_avg": "40.0",
                "pollutant_unit": "ppb",  # 40 ppb * 1.88 ≈ 75.2 µg/m³
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "station": "Unit Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM10",
                "pollutant_avg": "150.0",
                "pollutant_unit": "ppm",  # INVALID for PM10!
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert rec is not None
        p_dict = {p.name: p for p in rec.pollutants}
        # PM10 in ppm should have been rejected from pollutants
        assert "PM10" not in p_dict
        # CO converted to mg/m3
        assert "CO" in p_dict
        assert p_dict["CO"].unit == "mg/m³"
        assert abs(p_dict["CO"].value - (2.0 * 1.1456)) < 0.01
        # NO2 converted to ug/m3
        assert "NO2" in p_dict
        assert p_dict["NO2"].unit == "µg/m³"
        assert abs(p_dict["NO2"].value - (40.0 * 1.882)) < 0.01


@pytest.mark.asyncio
async def test_cpcb_preserves_numeric_zero() -> None:
    """Verify that a concentration of 0.0 is preserved and not replaced or omitted."""
    provider = CPCBProvider(api_key="mock_key")
    from datetime import datetime as dt_cls
    from datetime import timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    recent_ist_str = (dt_cls.now(ist_tz) - timedelta(hours=1)).strftime("%d-%m-%Y %H:%M:%S")

    mock_payload = {
        "records": [
            {
                "station": "Zero Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM2.5",
                "pollutant_avg": "0.0",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "station": "Zero Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM10",
                "pollutant_avg": "20.0",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "station": "Zero Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "NO2",
                "pollutant_avg": "15.0",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert rec is not None
        p_dict = {p.name: p for p in rec.pollutants}
        assert "PM2.5" in p_dict
        assert p_dict["PM2.5"].value == 0.0


@pytest.mark.asyncio
async def test_cpcb_converts_before_bounds_check_999_ppb_no2() -> None:
    """Scientific correctness: 999 ppb NO2 must be converted to ~1880 µg/m³ BEFORE validating the 1000 µg/m³ limit."""
    provider = CPCBProvider(api_key="mock_key")
    from datetime import datetime as dt_cls
    from datetime import timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    recent_ist_str = (dt_cls.now(ist_tz) - timedelta(hours=1)).strftime("%d-%m-%Y %H:%M:%S")

    mock_payload = {
        "records": [
            {
                "station": "Bounds Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "NO2",
                "pollutant_avg": "999.0",  # Raw value < 1000, BUT 999 ppb * 1.882 = 1880 µg/m³ > 1000 µg/m³!
                "pollutant_unit": "ppb",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "station": "Bounds Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM2.5",
                "pollutant_avg": "50.0",
                "pollutant_unit": "ug/m3",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert rec is not None
        p_names = [p.name for p in rec.pollutants]
        # NO2 must be rejected because its CONVERTED value (1880.12 µg/m³) exceeds physical bounds (1000.0)
        assert "NO2" not in p_names
        assert "PM2.5" in p_names


@pytest.mark.asyncio
async def test_cpcb_converts_before_bounds_check_100_ppm_co() -> None:
    """Scientific correctness: 100 ppm CO must be converted to ~114.5 mg/m³ BEFORE validating the 100 mg/m³ limit."""
    provider = CPCBProvider(api_key="mock_key")
    from datetime import datetime as dt_cls
    from datetime import timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    recent_ist_str = (dt_cls.now(ist_tz) - timedelta(hours=1)).strftime("%d-%m-%Y %H:%M:%S")

    mock_payload = {
        "records": [
            {
                "station": "Bounds Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "CO",
                "pollutant_avg": "100.0",  # Raw value <= 100, BUT 100 ppm * 1.1456 = 114.56 mg/m³ > 100 mg/m³!
                "pollutant_unit": "ppm",
                "averaging_period": "8 Hours",
                "hours_available": 8.0,
            },
            {
                "station": "Bounds Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM2.5",
                "pollutant_avg": "50.0",
                "pollutant_unit": "ug/m3",
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert rec is not None
        p_names = [p.name for p in rec.pollutants]
        # CO must be rejected because its CONVERTED value (114.56 mg/m³) exceeds physical bounds (100.0)
        assert "CO" not in p_names


@pytest.mark.asyncio
async def test_cpcb_missing_units_never_qualify_official() -> None:
    """Regulatory Integrity: Missing units must NEVER qualify for official NAQI calculation."""
    provider = CPCBProvider(api_key="mock_key")
    from datetime import datetime as dt_cls
    from datetime import timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    recent_ist_str = (dt_cls.now(ist_tz) - timedelta(hours=1)).strftime("%d-%m-%Y %H:%M:%S")

    # 3 pollutants with 24h averaging and coverage, but NO units provided
    mock_payload = {
        "records": [
            {
                "station": "NoUnit Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM2.5",
                "pollutant_avg": "80.0",
                # missing unit
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "station": "NoUnit Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "PM10",
                "pollutant_avg": "160.0",
                # missing unit
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
            {
                "station": "NoUnit Station, Delhi",
                "last_update": recent_ist_str,
                "pollutant_id": "NO2",
                "pollutant_avg": "40.0",
                # missing unit
                "averaging_period": "24 Hours",
                "hours_available": 24.0,
            },
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        rec = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert rec is not None
        # Must strictly reject official NAQI because units are unverified/missing
        assert rec.is_official_cpcb_naqi is False
        assert rec.naqi_status != "official_cpcb_naqi"


@pytest.mark.asyncio
async def test_cpcb_missing_unit_pollutant_cannot_change_aqi() -> None:
    """Regulatory Integrity: Missing-unit readings must never influence official or indicative AQI."""
    provider = CPCBProvider(api_key="mock_key")
    from datetime import datetime as dt_cls
    from datetime import timedelta, timezone

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    recent_ist_str = (dt_cls.now(ist_tz) - timedelta(hours=1)).strftime("%d-%m-%Y %H:%M:%S")

    # Baseline: PM2.5 = 60 ug/m3 (sub-index 100), PM10 = 100 ug/m3 (sub-index 100), NO2 = 40 ug/m3 (sub-index 50)
    # Expected official AQI = 100
    base_records = [
        {
            "station": "Test Station, Delhi",
            "last_update": recent_ist_str,
            "pollutant_id": "PM2.5",
            "pollutant_avg": "60.0",
            "pollutant_unit": "ug/m3",
            "averaging_period": "24 Hours",
            "hours_available": 24.0,
        },
        {
            "station": "Test Station, Delhi",
            "last_update": recent_ist_str,
            "pollutant_id": "PM10",
            "pollutant_avg": "100.0",
            "pollutant_unit": "ug/m3",
            "averaging_period": "24 Hours",
            "hours_available": 24.0,
        },
        {
            "station": "Test Station, Delhi",
            "last_update": recent_ist_str,
            "pollutant_id": "NO2",
            "pollutant_avg": "40.0",
            "pollutant_unit": "ug/m3",
            "averaging_period": "24 Hours",
            "hours_available": 24.0,
        },
    ]

    # Contaminated with a missing-unit reading within physical bounds (SO2 with 500.0 and empty unit)
    contaminated_records = list(base_records) + [
        {
            "station": "Test Station, Delhi",
            "last_update": recent_ist_str,
            "pollutant_id": "SO2",
            "pollutant_avg": "500.0",
            "pollutant_unit": "",  # missing unit
            "averaging_period": "24 Hours",
            "hours_available": 24.0,
        }
    ]

    mock_resp_base = MagicMock()
    mock_resp_base.status_code = 200
    mock_resp_base.json.return_value = {"records": base_records}

    mock_resp_contam = MagicMock()
    mock_resp_contam.status_code = 200
    mock_resp_contam.json.return_value = {"records": contaminated_records}

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp_base
        base_res = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert base_res is not None
        assert base_res.aqi == 100
        assert base_res.is_official_cpcb_naqi is True

        mock_get.return_value = mock_resp_contam
        contam_res = await provider.fetch_city_aqi("Delhi", 28.6139, 77.2090)
        assert contam_res is not None
        # AQI must remain unchanged at 100 despite the 9999.0 unknown-unit SO2
        assert contam_res.aqi == 100
        assert contam_res.dominant_pollutant != "SO2"
        # The unknown unit reading is preserved for transparency with unit="unknown"
        so2_reading = next((p for p in contam_res.pollutants if p.name == "SO2"), None)
        assert so2_reading is not None
        assert so2_reading.unit == "unknown"
        assert so2_reading.sub_index is None
