"""VayuShield AI Deterministic Impact Engine.

Deterministic Environmental and Financial Impact Calculation Engine:
- Honest calculations: Does NOT clamp negative savings to zero. Net financial increases
  or emissions increases are displayed honestly.
- Filters alternatives by geographic applicability (e.g. metro transit only in serviced cities).
- Separates local tailpipe particulates from non-exhaust wear and lifecycle energy emissions.
"""

from typing import Any

from app.core.exceptions import ResourceNotFoundError, ValidationError
from app.schemas.impact import HabitCategory, HabitImpactResult, HabitSwapDefinition
from app.services.impact.factors import EMISSION_FACTORS, HABIT_SWAP_REGISTRY

# City-specific energy and transit cost benchmarks (State Discoms / Retail Fuel 2024-2026)
CITY_BENCHMARK_COSTS: dict[str, dict[str, float]] = {
    "delhi": {"petrol_per_litre": 96.72, "metro_fare_per_km": 3.20},
    "mumbai": {"petrol_per_litre": 103.44, "metro_fare_per_km": 3.50},
    "bengaluru": {"petrol_per_litre": 102.86, "metro_fare_per_km": 3.40},
    "hyderabad": {"petrol_per_litre": 107.41, "metro_fare_per_km": 3.30},
    "chennai": {"petrol_per_litre": 100.75, "metro_fare_per_km": 3.25},
    "kolkata": {"petrol_per_litre": 104.95, "metro_fare_per_km": 2.80},
    "pune": {"petrol_per_litre": 103.74, "metro_fare_per_km": 3.20},
    "ahmedabad": {"petrol_per_litre": 96.42, "metro_fare_per_km": 2.90},
}


class ImpactEngine:
    """Deterministic Environmental and Financial Impact Calculation Engine."""

    @staticmethod
    def get_swap_definition(swap_id: str) -> HabitSwapDefinition:
        """Retrieve registered swap definition."""
        swap = HABIT_SWAP_REGISTRY.get(swap_id)
        if not swap:
            raise ResourceNotFoundError("Habit swap", swap_id)
        return swap

    @staticmethod
    def list_swaps(
        category: HabitCategory | None = None,
        city: str | None = None,
    ) -> list[HabitSwapDefinition]:
        """List registered sustainable habit alternatives, optionally filtered by category and city applicability."""
        swaps = list(HABIT_SWAP_REGISTRY.values())
        if category:
            swaps = [s for s in swaps if s.category == category]
        if city:
            city_clean = city.strip().lower()
            filtered = []
            for s in swaps:
                if s.applicable_cities is None:
                    filtered.append(s)
                elif any(c.lower() == city_clean for c in s.applicable_cities):
                    filtered.append(s)
            swaps = filtered
        return swaps

    @staticmethod
    def _validate_city(
        swap: HabitSwapDefinition, city: str | None
    ) -> tuple[str | None, dict[str, float] | None]:
        """Validate city applicability and return normalized city key and benchmark costs."""
        if swap.applicable_cities is not None:
            if not city or not city.strip():
                raise ValidationError(
                    f"'{swap.title}' requires a supported city to be specified. "
                    f"This swap is only applicable in: {', '.join(swap.applicable_cities)}.",
                    "city",
                )
            city_clean = city.strip().lower()
            if not any(c.lower() == city_clean for c in swap.applicable_cities):
                raise ValidationError(
                    f"'{swap.title}' is not available in {city}. "
                    f"This swap is only applicable in: {', '.join(swap.applicable_cities)}.",
                    "city",
                )
        city_key = city.strip().lower() if city else None
        city_costs = CITY_BENCHMARK_COSTS.get(city_key) if city_key else None
        return city_key, city_costs

    @staticmethod
    def _resolve_cost_rates(
        swap: HabitSwapDefinition,
        base_factors: dict[str, Any],
        alt_factors: dict[str, Any],
        city_costs: dict[str, float] | None,
        user_fuel_price_inr: float | None,
    ) -> tuple[float, float]:
        """Resolve cost rates factoring in city benchmarks and user overrides."""
        base_cost_rate = base_factors["cost_inr"]
        alt_cost_rate = alt_factors["cost_inr"]

        if city_costs:
            if swap.baseline_id == "solo_petrol_car" and "petrol_per_litre" in city_costs:
                base_cost_rate = round(city_costs["petrol_per_litre"] / 14.0, 2)
            if swap.alternative_id == "metro_rail" and "metro_fare_per_km" in city_costs:
                alt_cost_rate = city_costs["metro_fare_per_km"]

        if (
            user_fuel_price_inr is not None
            and user_fuel_price_inr > 0
            and swap.baseline_id == "solo_petrol_car"
        ):
            base_cost_rate = user_fuel_price_inr / 14.0

        return base_cost_rate, alt_cost_rate

    @staticmethod
    def _build_assumptions(
        swap: HabitSwapDefinition,
        base_factors: dict[str, Any],
        alt_factors: dict[str, Any],
        monthly_units: float,
        city: str | None,
        city_costs: dict[str, float] | None,
        inr_saved_month: float,
    ) -> list[str]:
        """Compile verified calculation assumptions and boundary documentation."""
        assumptions = [
            f"Baseline activity: {swap.baseline_name} generating ~{base_factors['co2e_kg'] * 1000:.0f} g CO2e and ~{base_factors['pm25_g']:.3f} g PM2.5 per {swap.unit_label.split()[0]}.",
            f"Alternative: {swap.alternative_name} generating ~{alt_factors['co2e_kg'] * 1000:.0f} g CO2e and ~{alt_factors['pm25_g']:.3f} g PM2.5 per {swap.unit_label.split()[0]}.",
            f"System boundary: {base_factors.get('system_boundary')} vs {alt_factors.get('system_boundary')}.",
            f"Activity scale: {monthly_units:,.1f} {swap.unit_label}.",
            f"Sources: {swap.source_citation} ({swap.source_year}) [{base_factors.get('section', 'General')}].",
        ]

        if city_costs and city:
            assumptions.append(
                f"Location Pricing: Applied city-specific transit & fuel benchmarks for {city.capitalize()} (petrol: ₹{city_costs.get('petrol_per_litre', 96.72)}/L, metro: ₹{city_costs.get('metro_fare_per_km', 3.20)}/km)."
            )
        elif city:
            assumptions.append(
                "Location Pricing: Standard national/Delhi benchmark costs applied (₹96.72/L petrol) as city-specific retail fuel rates were not specified."
            )

        if swap.alternative_id == "metro_rail":
            assumptions.append(
                "Emissions Boundary Note: Alternative (City Metro Rail) PM2.5 factor includes direct rail traction (zero direct tailpipe exhaust) plus minor track wear and station dust resuspension (0.001 g/p-km)."
            )

        if inr_saved_month < 0:
            assumptions.append(
                f"Economic Note: Adopting {swap.alternative_name} results in a net expenditure increase of ₹{abs(inr_saved_month):,.2f}/month compared to baseline fuel costs."
            )

        return assumptions

    def calculate_swap(
        self,
        swap_id: str,
        monthly_units: float,
        user_fuel_price_inr: float | None = None,
        city: str | None = None,
    ) -> HabitImpactResult:
        """Perform verified, deterministic environmental and cost savings calculation."""
        if monthly_units <= 0:
            raise ValidationError(
                "Monthly activity quantity must be greater than zero.", "monthly_units"
            )

        swap = self.get_swap_definition(swap_id)
        _, city_costs = self._validate_city(swap, city)

        base_factors = EMISSION_FACTORS.get(swap.baseline_id)
        alt_factors = EMISSION_FACTORS.get(swap.alternative_id)

        if not base_factors or not alt_factors:
            raise ValidationError(
                f"Missing verified emission factor registry for '{swap.baseline_id}' or '{swap.alternative_id}'."
            )

        base_co2e_kg = round(base_factors["co2e_kg"] * monthly_units, 2)
        base_pm25_g = round(base_factors["pm25_g"] * monthly_units, 2)

        base_cost_rate, alt_cost_rate = self._resolve_cost_rates(
            swap, base_factors, alt_factors, city_costs, user_fuel_price_inr
        )

        base_cost_inr = round(base_cost_rate * monthly_units, 2)
        alt_co2e_kg = round(alt_factors["co2e_kg"] * monthly_units, 2)
        alt_pm25_g = round(alt_factors["pm25_g"] * monthly_units, 2)
        alt_cost_inr = round(alt_cost_rate * monthly_units, 2)

        co2e_avoided_month = round(base_co2e_kg - alt_co2e_kg, 2)
        co2e_avoided_year = round(co2e_avoided_month * 12.0, 2)
        pm25_avoided_month = round(base_pm25_g - alt_pm25_g, 2)
        pm25_avoided_year = round(pm25_avoided_month * 12.0, 2)
        inr_saved_month = round(base_cost_inr - alt_cost_inr, 2)
        inr_saved_year = round(inr_saved_month * 12.0, 2)

        assumptions = self._build_assumptions(
            swap,
            base_factors,
            alt_factors,
            monthly_units,
            city,
            city_costs,
            inr_saved_month,
        )

        return HabitImpactResult(
            swap_id=swap.swap_id,
            category=swap.category,
            title=swap.title,
            monthly_units=monthly_units,
            unit_label=swap.unit_label,
            co2e_avoided_kg_month=co2e_avoided_month,
            co2e_avoided_kg_year=co2e_avoided_year,
            pm25_avoided_g_month=pm25_avoided_month,
            pm25_avoided_g_year=pm25_avoided_year,
            inr_saved_month=inr_saved_month,
            inr_saved_year=inr_saved_year,
            baseline_co2e_kg=base_co2e_kg,
            alternative_co2e_kg=alt_co2e_kg,
            baseline_pm25_g=base_pm25_g,
            alternative_pm25_g=alt_pm25_g,
            baseline_cost_inr=base_cost_inr,
            alternative_cost_inr=alt_cost_inr,
            source_citation=swap.source_citation,
            source_year=swap.source_year,
            source_url=swap.source_url,
            uncertainty=swap.uncertainty,
            assumptions=assumptions,
        )
