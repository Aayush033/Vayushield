"""Tests for CPCB NAQI Normalizer and Sub-Index Calculations."""

from app.schemas.air_quality import AQICategory, PollutantReading
from app.services.air_quality.normalizer import (
    calculate_sub_index,
    compute_indian_naqi,
    get_aqi_category_info,
)


def test_pm25_sub_index_breakpoints() -> None:
    """Verify official CPCB PM2.5 breakpoints."""
    # Good range (0-30 -> 0-50)
    assert calculate_sub_index("PM2.5", 0.0) == 0.0
    assert calculate_sub_index("PM2.5", 15.0) == 25.0
    assert calculate_sub_index("PM2.5", 30.0) == 50.0

    # Satisfactory range (30.1-60 -> 51-100)
    assert calculate_sub_index("PM2.5", 60.0) == 100.0

    # Severe range (250.1-500 -> 401-500)
    assert calculate_sub_index("PM2.5", 250.1) == 401.0
    assert calculate_sub_index("PM2.5", 500.0) == 500.0


def test_pm10_sub_index_breakpoints() -> None:
    """Verify official CPCB PM10 breakpoints."""
    assert calculate_sub_index("PM10", 50.0) == 50.0
    assert calculate_sub_index("PM10", 100.0) == 100.0
    assert calculate_sub_index("PM10", 250.0) == 200.0


def test_co_sub_index_breakpoints() -> None:
    """Verify CO breakpoints (mg/m³)."""
    assert calculate_sub_index("CO", 1.0) == 50.0
    assert calculate_sub_index("CO", 2.0) == 100.0
    assert calculate_sub_index("CO", 10.0) == 200.0


def test_aqi_category_mapping() -> None:
    """Verify NAQI category classifications."""
    assert get_aqi_category_info(45)[0] == AQICategory.GOOD
    assert get_aqi_category_info(85)[0] == AQICategory.SATISFACTORY
    assert get_aqi_category_info(150)[0] == AQICategory.MODERATE
    assert get_aqi_category_info(250)[0] == AQICategory.POOR
    assert get_aqi_category_info(350)[0] == AQICategory.VERY_POOR
    assert get_aqi_category_info(450)[0] == AQICategory.SEVERE


def test_compute_indian_naqi_rules() -> None:
    """Verify NAQI requires at least 3 pollutants with PM10 or PM2.5."""
    pollutants = [
        PollutantReading(name="PM2.5", value=75.0, unit="µg/m³"),
        PollutantReading(name="PM10", value=150.0, unit="µg/m³"),
        PollutantReading(name="NO2", value=45.0, unit="µg/m³"),
    ]
    aqi, dominant, category, color, adv = compute_indian_naqi(pollutants)

    assert aqi is not None
    assert aqi > 0
    assert dominant in ("PM2.5", "PM10")
    assert category in (AQICategory.MODERATE, AQICategory.POOR)
    assert len(color) == 7
