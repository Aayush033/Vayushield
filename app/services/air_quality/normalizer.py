"""CPCB National Air Quality Index (NAQI) Normalizer and Calculator.

Implements the official Central Pollution Control Board (CPCB) methodology:
- 24-hour averaging for PM2.5, PM10, NO2, SO2, NH3, and Pb.
- 8-hour averaging for CO and O3.
- Minimum data completeness of 16 hours required for an official sub-index.
- Overall AQI computed only when at least 3 valid pollutants are available,
  including at least one particulate matter fraction (PM2.5 or PM10).
- Overall AQI = max(valid sub-indices).
- Covers all 8 officially designated Indian NAQI pollutants where validated data is present.
"""

from typing import NamedTuple

from app.schemas.air_quality import AQICategory, PollutantReading

# Official Indian CPCB NAQI Breakpoint Registry (Covering all 8 designated pollutants)
# Breakpoints are defined continuously to ensure fractional values (e.g. 30.05)
# map without artificial boundary gaps.
# Format: (B_lo, B_hi, I_lo, I_hi)
CPCB_BREAKPOINTS: dict[str, list[tuple[float, float, int, int]]] = {
    "PM2.5": [
        (0.0, 30.0, 0, 50),
        (30.0, 60.0, 51, 100),
        (60.0, 90.0, 101, 200),
        (90.0, 120.0, 201, 300),
        (120.0, 250.0, 301, 400),
        (250.0, 500.0, 401, 500),
    ],
    "PM10": [
        (0.0, 50.0, 0, 50),
        (50.0, 100.0, 51, 100),
        (100.0, 250.0, 101, 200),
        (250.0, 350.0, 201, 300),
        (350.0, 430.0, 301, 400),
        (430.0, 500.0, 401, 500),
    ],
    "NO2": [
        (0.0, 40.0, 0, 50),
        (40.0, 80.0, 51, 100),
        (80.0, 180.0, 101, 200),
        (180.0, 280.0, 201, 300),
        (280.0, 400.0, 301, 400),
        (400.0, 500.0, 401, 500),
    ],
    "SO2": [
        (0.0, 40.0, 0, 50),
        (40.0, 80.0, 51, 100),
        (80.0, 380.0, 101, 200),
        (380.0, 800.0, 201, 300),
        (800.0, 1600.0, 301, 400),
        (1600.0, 2000.0, 401, 500),
    ],
    "CO": [
        (0.0, 1.0, 0, 50),
        (1.0, 2.0, 51, 100),
        (2.0, 10.0, 101, 200),
        (10.0, 17.0, 201, 300),
        (17.0, 34.0, 301, 400),
        (34.0, 50.0, 401, 500),
    ],
    "O3": [
        (0.0, 50.0, 0, 50),
        (50.0, 100.0, 51, 100),
        (100.0, 168.0, 101, 200),
        (168.0, 208.0, 201, 300),
        (208.0, 748.0, 301, 400),
        (748.0, 1000.0, 401, 500),
    ],
    "NH3": [
        (0.0, 200.0, 0, 50),
        (200.0, 400.0, 51, 100),
        (400.0, 800.0, 101, 200),
        (800.0, 1200.0, 201, 300),
        (1200.0, 1800.0, 301, 400),
        (1800.0, 2500.0, 401, 500),
    ],
    "PB": [
        (0.0, 0.5, 0, 50),
        (0.5, 1.0, 51, 100),
        (1.0, 2.0, 101, 200),
        (2.0, 3.0, 201, 300),
        (3.0, 3.5, 301, 400),
        (3.5, 5.0, 401, 500),
    ],
}

# CPCB AQI Category Metadata: (Name, MinAQI, MaxAQI, ColorCode, Public Health Advisory)
AQI_CATEGORY_METADATA: list[tuple[AQICategory, int, int, str, str]] = [
    (
        AQICategory.GOOD,
        0,
        50,
        "#00b050",
        "Minimal health impact. Air quality is considered safe for normal outdoor activities.",
    ),
    (
        AQICategory.SATISFACTORY,
        51,
        100,
        "#92d050",
        "Minor breathing discomfort to sensitive people. Normal outdoor activity permitted.",
    ),
    (
        AQICategory.MODERATE,
        101,
        200,
        "#ffc000",
        "Breathing discomfort to people with asthma, heart and lung diseases. Sensitive groups should reduce heavy outdoor exertion.",
    ),
    (
        AQICategory.POOR,
        201,
        300,
        "#ff7e00",
        "Breathing discomfort to most people on prolonged exposure. Avoid morning and late evening intense outdoor workouts.",
    ),
    (
        AQICategory.VERY_POOR,
        301,
        400,
        "#ff0000",
        "Respiratory illness on prolonged exposure. Vulnerable groups must stay indoors. Use N95/FFP2 masks outdoors.",
    ),
    (
        AQICategory.SEVERE,
        401,
        500,
        "#8f3f97",
        "Affects healthy people and seriously impacts those with existing conditions. Strictly avoid outdoor exercise; seal windows and run HEPA purifiers.",
    ),
]


class NAQIComputationResult(NamedTuple):
    """Detailed result of Indian NAQI evaluation with explicit compliance semantics."""

    aqi: int | None
    dominant_pollutant: str | None
    category: AQICategory
    category_color: str
    health_advisory: str
    is_official_cpcb_naqi: bool
    naqi_status: str
    missing_required_pollutants: list[str]


def calculate_sub_index(
    pollutant: str, concentration: float, unit: str | None = None
) -> float | None:
    """Calculate the sub-index for a specific pollutant using official CPCB linear interpolation formula.

    Formula: Ip = [(I_hi - I_lo) / (B_hi - B_lo)] * (Cp - B_lo) + I_lo
    Handles continuous float breakpoint boundaries without gaps.
    """
    if concentration < 0:
        return None

    if unit is not None and unit.strip().lower() in ("unknown", "unspecified", "none", ""):
        return None

    norm_name = pollutant.upper().replace(".", "").strip()
    if norm_name == "PM25":
        norm_name = "PM2.5"
    elif norm_name == "LEAD":
        norm_name = "PB"

    breakpoints = CPCB_BREAKPOINTS.get(norm_name)
    if not breakpoints:
        return None

    if concentration == 0.0:
        return 0.0

    for idx, (b_lo, b_hi, i_lo, i_hi) in enumerate(breakpoints):
        # First interval includes b_lo (usually 0.0); subsequent intervals are (b_lo, b_hi]
        is_in_range = (
            (b_lo <= concentration <= b_hi) if idx == 0 else (b_lo < concentration <= b_hi)
        )
        if is_in_range:
            sub = ((i_hi - i_lo) / (b_hi - b_lo)) * (concentration - b_lo) + i_lo
            return round(sub, 1)

    # Beyond highest breakpoint: extrapolate up to 500
    last_b_lo, last_b_hi, last_i_lo, last_i_hi = breakpoints[-1]
    if concentration > last_b_hi:
        sub = ((last_i_hi - last_i_lo) / (last_b_hi - last_b_lo)) * (
            concentration - last_b_lo
        ) + last_i_lo
        return min(500.0, round(sub, 1))

    return None


def get_aqi_category_info(aqi_value: int) -> tuple[AQICategory, str, str]:
    """Return (Category, HexColor, HealthAdvisory) for a given Indian AQI value."""
    if aqi_value < 0:
        return AQICategory.UNKNOWN, "#888888", "No data available."

    for category, min_val, max_val, color, advisory in AQI_CATEGORY_METADATA:
        if min_val <= aqi_value <= max_val:
            return category, color, advisory

    # If > 500, classified as Severe emergency
    return (
        AQICategory.SEVERE,
        "#7e0023",
        "Severe emergency air pollution level. Extreme health hazard for all individuals.",
    )


def compute_detailed_naqi(
    pollutants: list[PollutantReading],
    is_24h_averaged: bool = False,
    hours_available: float = 24.0,
) -> NAQIComputationResult:
    """Compute Indian National AQI with strict CPCB methodological compliance checking.

    Official CPCB NAQI Requirements:
    1. At least 3 valid pollutant sub-indices.
    2. At least one particulate fraction (PM2.5 or PM10) present.
    3. Proper averaging periods (24h for particulate/gas, 8h for CO/O3).
    4. Minimum data completeness of 16 hours.

    If requirements are not met, the result is explicitly flagged as NOT official CPCB NAQI,
    and classified as an indicative sub-index or model indicator.
    """
    valid_sub_indices: list[tuple[str, float]] = []
    has_particulate = False
    present_names: set[str] = set()

    for p in pollutants:
        # Do not calculate a pollutant sub-index for unknown or missing units
        unit_str = getattr(p, "unit", "") or ""
        if unit_str.strip().lower() in ("unknown", "unspecified", "none", ""):
            p.sub_index = None
            p.category = None
            continue

        sub = calculate_sub_index(p.name, p.value)
        p.sub_index = sub
        if sub is not None:
            cat, _, _ = get_aqi_category_info(int(round(sub)))
            p.category = cat
            valid_sub_indices.append((p.name, sub))
            norm = p.name.upper().replace(".", "")
            present_names.add(norm)
            if norm in ("PM25", "PM10"):
                has_particulate = True

    missing_reqs: list[str] = []
    if not has_particulate:
        missing_reqs.append("Particulate matter (PM2.5 or PM10)")
    if len(valid_sub_indices) < 3:
        needed = 3 - len(valid_sub_indices)
        missing_reqs.append(f"At least {needed} additional pollutant parameter(s)")
    if not is_24h_averaged:
        missing_reqs.append("24-hour (or 8-hour for CO/O3) regulatory averaging period")
    if hours_available < 16.0:
        missing_reqs.append(
            f"16-hour minimum completeness threshold (only {hours_available:.1f}h available)"
        )

    if not valid_sub_indices:
        return NAQIComputationResult(
            aqi=None,
            dominant_pollutant=None,
            category=AQICategory.UNKNOWN,
            category_color="#888888",
            health_advisory="Insufficient monitoring data to calculate NAQI.",
            is_official_cpcb_naqi=False,
            naqi_status="insufficient_data",
            missing_required_pollutants=missing_reqs,
        )

    dominant, max_sub = max(valid_sub_indices, key=lambda item: item[1])
    aqi_val = int(round(max_sub))
    cat, color, base_adv = get_aqi_category_info(aqi_val)

    # Full CPCB compliance check
    is_official = (
        len(valid_sub_indices) >= 3
        and has_particulate
        and is_24h_averaged
        and hours_available >= 16.0
    )

    if is_official:
        naqi_status = "official_cpcb_naqi"
        advisory = base_adv
    elif len(valid_sub_indices) >= 3 and has_particulate:
        naqi_status = "instantaneous_ground_estimate"
        advisory = (
            f"{base_adv} [Note: Indicative estimate from instantaneous ground telemetry; "
            f"official CPCB NAQI requires verified 24-hr/8-hr averaging with >=16h data completeness.]"
        )
    elif has_particulate:
        naqi_status = "partial_parameter_estimate"
        advisory = (
            f"{base_adv} [Note: Calculated from {len(valid_sub_indices)} available parameter(s); "
            f"CPCB NAQI requires at least 3 parameters with >=16h averaging.]"
        )
    else:
        naqi_status = "indicative_subindex_no_particulate"
        advisory = (
            f"{base_adv} [Note: Particulate matter missing; indicative gaseous sub-index only.]"
        )

    return NAQIComputationResult(
        aqi=aqi_val,
        dominant_pollutant=dominant,
        category=cat,
        category_color=color,
        health_advisory=advisory,
        is_official_cpcb_naqi=is_official,
        naqi_status=naqi_status,
        missing_required_pollutants=missing_reqs,
    )


def compute_indian_naqi(
    pollutants: list[PollutantReading],
    is_24h_averaged: bool = False,
    hours_available: float = 24.0,
) -> tuple[int | None, str | None, AQICategory, str, str]:
    """Compute Indian National AQI.

    Returns:
    (aqi, dominant_pollutant, category, color, advisory)
    """
    res = compute_detailed_naqi(
        pollutants=pollutants,
        is_24h_averaged=is_24h_averaged,
        hours_available=hours_available,
    )
    return res.aqi, res.dominant_pollutant, res.category, res.category_color, res.health_advisory
