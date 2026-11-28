"""Tests for Household CADR Calculator and Ventilation Timeline."""

from app.services.household.recommendation_engine import HouseholdRecommendationEngine


def test_room_cadr_calculator() -> None:
    """Verify room volume, ACH, and required CADR calculations."""
    engine = HouseholdRecommendationEngine()
    # 4m x 3.5m x 3m = 42 m³
    res = engine.calculate_room_clean_air(
        length_m=4.0, width_m=3.5, height_m=3.0, existing_cadr=250.0
    )

    assert res.room_area_m2 == 14.0
    assert res.room_volume_m3 == 42.0

    # Required CADR = 42 * 4.5 = 189 m³/h
    assert res.required_cadr_m3h == 189.0

    # Achieved ACH = 250 / 42 = 5.95 ACH -> Adequate (>= 4.5)
    assert res.achieved_ach >= 5.9
    assert res.adequacy_status == "Adequate"
    assert res.time_to_clear_80pct_minutes is not None
    assert res.time_to_clear_80pct_minutes < 25.0


def test_undersized_cadr() -> None:
    """Verify undersized purifier detection."""
    engine = HouseholdRecommendationEngine()
    # Large room 8m x 6m x 3m = 144 m³ with small 100 m³/h purifier
    res = engine.calculate_room_clean_air(
        length_m=8.0, width_m=6.0, height_m=3.0, existing_cadr=100.0
    )

    assert res.achieved_ach < 1.0
    assert res.adequacy_status == "Undersized"


def test_ventilation_timeline_inversion_rules() -> None:
    """Verify atmospheric boundary layer inversion schedule."""
    engine = HouseholdRecommendationEngine()
    timeline = engine.build_ventilation_timeline(forecast_records=[])

    assert len(timeline) == 24

    # Morning 8 AM slot must flag High inversion with heuristic disclaimer
    slot_8am = next(s for s in timeline if s.hour_24 == 8)
    assert "High" in slot_8am.thermal_inversion_risk
    assert "General Heuristic" in slot_8am.thermal_inversion_risk
    assert "Seal" in slot_8am.recommendation

    # Midday 1 PM slot must flag Low inversion with heuristic disclaimer
    slot_1pm = next(s for s in timeline if s.hour_24 == 13)
    assert "Low" in slot_1pm.thermal_inversion_risk
    assert "General Heuristic" in slot_1pm.thermal_inversion_risk
    assert "Ventilation" in slot_1pm.recommendation


def test_timeline_preserves_slot_timestamp_and_forecast_start() -> None:
    """Verify timeline begins at forecast start and preserves ISO slot timestamps across days."""
    from app.schemas.air_quality import HourlyForecastRecord

    engine = HouseholdRecommendationEngine()

    # Suppose forecast starts at 15:00 on Day 1 and runs to 14:00 on Day 2
    mock_records = [
        HourlyForecastRecord(
            time=f"2026-11-20T{(15 + i) % 24:02d}:00",
            pm2_5=85.0 if i % 2 == 0 else 150.0,
            pm10=160.0,
        )
        for i in range(24)
    ]

    timeline = engine.build_ventilation_timeline(forecast_records=mock_records)
    assert len(timeline) == 24

    # First slot must correspond to 15:00 (the start of the forecast)
    assert timeline[0].hour_24 == 15
    assert timeline[0].slot_timestamp == "2026-11-20T15:00"

    # All slots must have populated slot_timestamps
    for s in timeline:
        assert s.slot_timestamp is not None
        assert "2026-11-20T" in s.slot_timestamp


def test_missing_forecast_does_not_claim_optimal_ventilation() -> None:
    """Verify missing forecast data results in cautious guidance rather than falsely optimal claim."""
    engine = HouseholdRecommendationEngine()
    # Empty forecast
    timeline = engine.build_ventilation_timeline(forecast_records=[])
    slot_midday = next(s for s in timeline if s.hour_24 == 13)

    # Must say Cautious rather than Optimal Cross-Ventilation
    assert "Cautious" in slot_midday.recommendation or "Brief" in slot_midday.recommendation
    assert "unavailable" in slot_midday.rationale.lower()
