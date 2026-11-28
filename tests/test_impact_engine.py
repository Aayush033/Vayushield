"""Tests for Deterministic Impact Engine, Net-Negative Accounting, and Geographic Scoping."""

import pytest

from app.core.exceptions import ResourceNotFoundError, ValidationError
from app.schemas.impact import HabitCategory
from app.services.impact.impact_engine import ImpactEngine


def test_list_swaps_and_categories() -> None:
    """Verify registered habit swaps across categories."""
    engine = ImpactEngine()
    swaps = engine.list_swaps()
    assert len(swaps) >= 8

    transport_swaps = engine.list_swaps(HabitCategory.TRANSPORT)
    assert len(transport_swaps) >= 3
    assert any(s.swap_id == "car_to_metro" for s in transport_swaps)


def test_car_to_metro_calculation() -> None:
    """Verify deterministic calculations for car to metro swap."""
    engine = ImpactEngine()
    result = engine.calculate_swap(swap_id="car_to_metro", monthly_units=400.0, city="Delhi")

    # 400 km * (0.155 - 0.018) = 400 * 0.137 = 54.8 kg CO2e
    assert result.co2e_avoided_kg_month == 54.8
    assert result.co2e_avoided_kg_year == round(54.8 * 12.0, 2)

    # 400 km * (0.030 - 0.001) = 11.6 g PM2.5 (including rail track/resuspension boundary)
    assert result.pm25_avoided_g_month == 11.6
    assert result.pm25_avoided_g_year == 139.2

    # 400 km * (₹6.91 - ₹3.20) = 400 * 3.71 = ₹1484.0
    assert result.inr_saved_month == 1484.0
    assert result.inr_saved_year == 1484.0 * 12.0

    assert len(result.assumptions) >= 3


def test_unclamped_net_negative_financial_savings() -> None:
    """Verify that switching to cleaner but more expensive fuel honestly reports negative savings."""
    engine = ImpactEngine()
    # 60 units of firewood replaced by domestic LPG
    # Baseline firewood cost: 60 * ₹8.0 = ₹480
    # Alternative LPG cost: 60 * ₹19.04 = ₹1,142.40
    # True net financial savings: ₹480 - ₹1142.40 = -₹662.40 (a net expense increase)
    result = engine.calculate_swap(swap_id="biomass_to_lpg", monthly_units=60.0)

    assert result.pm25_avoided_g_month > 0, "PM2.5 must decrease significantly"
    assert result.inr_saved_month < 0, "Financial savings must NOT be artificially clamped to 0"
    assert result.inr_saved_month == -662.40
    assert any("expenditure increase" in a.lower() for a in result.assumptions)


def test_city_specific_metro_availability() -> None:
    """Verify metro transit is available only in metro-serviced Indian cities."""
    engine = ImpactEngine()
    # Delhi has operational metro
    delhi_swaps = engine.list_swaps(city="Delhi")
    assert any(s.swap_id == "car_to_metro" for s in delhi_swaps)

    # Ludhiana does not have an operational metro system
    ludhiana_swaps = engine.list_swaps(city="Ludhiana")
    assert not any(s.swap_id == "car_to_metro" for s in ludhiana_swaps)
    # But universal swaps like carpooling must still be available
    assert any(s.swap_id == "car_to_carpool" for s in ludhiana_swaps)


def test_leaf_burning_to_compost_calculation() -> None:
    """Verify open leaf burning to composting impact."""
    engine = ImpactEngine()
    result = engine.calculate_swap(swap_id="leaf_burning_to_compost", monthly_units=50.0)

    # 50 kg * (1.10 - 0.05) = 50 * 1.05 = 52.5 kg CO2e
    assert result.co2e_avoided_kg_month == 52.5

    # 50 kg * (8.5 - 0.0) = 425.0 grams PM2.5
    assert result.pm25_avoided_g_month == 425.0


def test_custom_fuel_price_override() -> None:
    """Verify custom fuel price updates cost savings without changing emission physics."""
    engine = ImpactEngine()
    standard = engine.calculate_swap(swap_id="car_to_metro", monthly_units=100.0, city="Delhi")
    custom = engine.calculate_swap(
        swap_id="car_to_metro",
        monthly_units=100.0,
        user_fuel_price_inr=112.0,
        city="Delhi",
    )

    # Emissions must be identical
    assert custom.co2e_avoided_kg_month == standard.co2e_avoided_kg_month
    assert custom.pm25_avoided_g_month == standard.pm25_avoided_g_month

    # Cost savings must reflect higher fuel price (112/14 = 8.0/km vs 96.72/14 = 6.91/km)
    assert custom.inr_saved_month > standard.inr_saved_month


def test_invalid_input_validation() -> None:
    """Verify engine raises ValidationError on zero or negative units."""
    engine = ImpactEngine()
    with pytest.raises(ValidationError):
        engine.calculate_swap(swap_id="car_to_metro", monthly_units=0.0)

    with pytest.raises(ResourceNotFoundError):
        engine.calculate_swap(swap_id="non_existent_swap", monthly_units=100.0)


def test_metro_swap_rejected_for_unserviced_city_backend() -> None:
    """Verify backend enforces metro availability and rejects calculation for unserviced cities."""
    engine = ImpactEngine()
    # Delhi has operational metro -> succeeds
    res_delhi = engine.calculate_swap(swap_id="car_to_metro", monthly_units=100.0, city="Delhi")
    assert res_delhi.co2e_avoided_kg_month > 0

    # Ludhiana has NO metro -> backend must reject with ValidationError
    with pytest.raises(ValidationError) as exc_info:
        engine.calculate_swap(swap_id="car_to_metro", monthly_units=100.0, city="Ludhiana")
    assert "not available in Ludhiana" in str(exc_info.value)


def test_city_specific_cost_benchmarks() -> None:
    """Verify city-specific fuel costs apply to Mumbai vs Delhi."""
    engine = ImpactEngine()
    res_delhi = engine.calculate_swap(swap_id="car_to_metro", monthly_units=100.0, city="Delhi")
    res_mumbai = engine.calculate_swap(swap_id="car_to_metro", monthly_units=100.0, city="Mumbai")

    # In Mumbai, petrol is ₹103.44/L (> Delhi ₹96.72), and metro is ₹3.50/km (> Delhi ₹3.20)
    # Baseline car cost in Mumbai is higher than Delhi
    assert res_mumbai.baseline_cost_inr > res_delhi.baseline_cost_inr
    assert any("Mumbai" in a for a in res_mumbai.assumptions)


def test_metro_pm25_boundary_note_present() -> None:
    """Verify metro transport does not claim zero total PM2.5 without boundary disclaimer."""
    engine = ImpactEngine()
    res = engine.calculate_swap(swap_id="car_to_metro", monthly_units=100.0, city="Delhi")
    assert any("direct tailpipe" in a.lower() for a in res.assumptions)
