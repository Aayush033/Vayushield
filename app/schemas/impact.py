"""VayuShield AI Impact Simulation Schemas."""

from enum import Enum

from pydantic import BaseModel, Field


class HabitCategory(str, Enum):
    """Categories of everyday lifestyle emission sources."""

    TRANSPORT = "transport"
    COOKING_HEATING = "cooking_heating"
    WASTE = "waste"
    HOUSEHOLD = "household"


class UncertaintyLevel(str, Enum):
    """Degree of scientific uncertainty for calculation."""

    LOW = "Low (Validated national emission factors & fuel tests)"
    MEDIUM = "Medium (Standard regional averages, varies with driving/equipment)"
    HIGH = "High (Depends heavily on fuel moisture, combustion efficiency)"


class HabitOption(BaseModel):
    """Individual habit profile option."""

    id: str
    category: HabitCategory
    title: str
    description: str
    unit_label: str  # e.g., "km per day", "kg fuel per day", "batches per month"
    default_quantity: float
    min_quantity: float
    max_quantity: float


class HabitSwapDefinition(BaseModel):
    """Definition of a baseline habit vs its recommended sustainable alternative."""

    swap_id: str
    category: HabitCategory
    title: str
    description: str
    baseline_id: str
    baseline_name: str
    alternative_id: str
    alternative_name: str
    unit_label: str
    default_monthly_units: float
    source_citation: str
    source_year: int
    source_url: str
    uncertainty: UncertaintyLevel
    system_boundary: str = "direct_tailpipe_and_combustion"
    applicable_cities: list[str] | None = None


class HabitImpactResult(BaseModel):
    """Calculated deterministic impact of adopting a sustainable habit swap."""

    swap_id: str
    category: HabitCategory
    title: str
    monthly_units: float
    unit_label: str
    co2e_avoided_kg_month: float
    co2e_avoided_kg_year: float
    pm25_avoided_g_month: float
    pm25_avoided_g_year: float
    inr_saved_month: float
    inr_saved_year: float
    baseline_co2e_kg: float
    alternative_co2e_kg: float
    baseline_pm25_g: float
    alternative_pm25_g: float
    baseline_cost_inr: float
    alternative_cost_inr: float
    source_citation: str
    source_year: int
    source_url: str
    uncertainty: UncertaintyLevel
    assumptions: list[str] = Field(default_factory=list)
    scientific_disclaimer: str = (
        "Emissions avoided represent mass-based reductions at the emission source. "
        "They do not directly correlate 1:1 with personal lung dose or neighbourhood AQI, "
        "which are governed by atmospheric dispersion, weather, and topography."
    )


class CalculateImpactRequest(BaseModel):
    """Request payload to simulate habit swap impact."""

    swap_id: str
    monthly_units: float = Field(gt=0, description="Quantity of baseline activity per month")
    user_fuel_price_inr: float | None = None
    city: str | None = None
