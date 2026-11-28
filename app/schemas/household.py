"""VayuShield AI Household Protection Schemas."""

from enum import Enum

from pydantic import BaseModel, Field


class CommuteMode(str, Enum):
    """Primary household commuting modes."""

    SOLO_PETROL_CAR = "solo_petrol_car"
    SOLO_DIESEL_CAR = "solo_diesel_car"
    CARPOOL = "carpool"
    METRO_RAIL = "metro_rail"
    PUBLIC_BUS = "public_bus"
    TWO_WHEELER = "petrol_two_wheeler"
    ELECTRIC_VEHICLE = "electric_two_wheeler"
    WALKING_CYCLING = "cycling_walking"


class CookingFuelType(str, Enum):
    """Household cooking fuel categories."""

    LPG = "lpg"
    PNG = "png"
    INDUCTION = "induction"
    BIOMASS = "biomass"


class HouseholdProfileSchema(BaseModel):
    """User household profile representation."""

    city: str = Field(default="Delhi", min_length=2, max_length=100)
    household_size: int = Field(default=4, ge=1, le=20)
    daily_commute_km: float = Field(default=15.0, ge=0.0, le=200.0)
    primary_commute_mode: CommuteMode = CommuteMode.SOLO_PETROL_CAR
    cooking_fuel: CookingFuelType = CookingFuelType.LPG
    heating_fuel: str = Field(default="none")
    room_length_m: float = Field(default=4.0, gt=0.5, le=30.0)
    room_width_m: float = Field(default=3.5, gt=0.5, le=30.0)
    room_height_m: float = Field(default=3.0, gt=1.5, le=10.0)
    existing_purifier_cadr: float = Field(default=0.0, ge=0.0, le=2000.0)
    has_children: bool = False
    has_elderly: bool = False
    has_respiratory_risk: bool = False
    consent_given: bool = False


class RoomCleanAirResult(BaseModel):
    """Deterministic Clean Air Delivery Rate (CADR) & Room Sizing Analysis."""

    room_volume_m3: float
    room_area_m2: float
    recommended_ach: float = 4.5  # Recommended Air Changes per Hour
    required_cadr_m3h: float
    existing_cadr_m3h: float
    achieved_ach: float
    adequacy_status: str  # "Adequate", "Marginal", "Undersized", "No Purifier"
    time_to_clear_80pct_minutes: float | None = None
    assumptions: list[str] = Field(default_factory=list)
    safety_guidelines: list[str] = Field(default_factory=list)


class VentilationSlot(BaseModel):
    """Single hour recommendation on the adaptive ventilation timeline."""

    time_label: str  # e.g., "08:00 AM", "12:00 PM"
    hour_24: int
    recommendation: str  # "Seal Windows & Filter", "Safe Brief Ventilation", "Moderate"
    status_color: str
    rationale: str
    pm25_estimate: float | None = None
    thermal_inversion_risk: str  # "High", "Moderate", "Low"
    slot_timestamp: str | None = None  # Full ISO timestamp identifying forecast slot


class HouseholdAirShieldResponse(BaseModel):
    """Full personalized household protection response."""

    profile: HouseholdProfileSchema
    room_analysis: RoomCleanAirResult
    ventilation_timeline: list[VentilationSlot]
    practical_hacks: list[dict[str, str]]
    ai_personalized_plan: str | None = None
    ai_metadata: dict[str, object] | None = None
    privacy_disclosure: str = ""
