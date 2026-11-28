# VayuShield AI — Environmental Data Sources, Standards & Scientific Methodology

This document outlines the primary scientific references, environmental agencies, emission registries, and calculation methodologies underpinning **VayuShield AI**.

---

## 1. Ambient Air Quality & National AQI Standards

### Central Pollution Control Board (CPCB), Ministry of Environment, Forest and Climate Change (MoEFCC), Government of India
- **Resource**: National Air Quality Index (NAQI) Technical Report & Guidelines (2014/2015).
- **URL**: [https://cpcb.nic.in/](https://cpcb.nic.in/) / [https://app.cpcbccr.com/AQI_India/](https://app.cpcbccr.com/AQI_India/)
- **Application & Regulatory Rules**:
  - Implementation of official Indian CPCB sub-index linear interpolation formula:
    $$I_p = \frac{I_{HI} - I_{LO}}{B_{HI} - B_{LO}} \times (C_p - B_{LO}) + I_{LO}$$
  - Full breakpoint ranges covering all 8 designated Indian pollutants: $\text{PM}_{2.5}$, $\text{PM}_{10}$, $\text{NO}_2$, $\text{SO}_2$, $\text{CO}$, $\text{O}_3$, $\text{NH}_3$, and $\text{Pb}$.
  - Continuous boundary interpolation ensuring fractional concentrations map smoothly without gaps.
  - Indian NAQI 6-category classification: **Good (0-50)**, **Satisfactory (51-100)**, **Moderate (101-200)**, **Poor (201-300)**, **Very Poor (301-400)**, and **Severe (401-500)**.
  - **Aggregation Rules**:
    1. Overall AQI requires at least 3 valid monitored pollutants.
    2. At least one particulate fraction ($\text{PM}_{10}$ or $\text{PM}_{2.5}$) must be present.
    3. Regulatory averaging requirements: 24-hour averaging for particulates, $\text{NO}_2$, $\text{SO}_2$, $\text{NH}_3$, and $\text{Pb}$; 8-hour moving averaging for $\text{CO}$ and $\text{O}_3$.
    4. Minimum data completeness requirement: 16 hours of valid readings per averaging period.
    5. Overall AQI is the maximum of the valid sub-indices.
    6. Datasets failing averaging completeness or pollutant counts are classified as indicative estimates and never mislabelled as official CPCB NAQI.

### Open Government Data Platform India (data.gov.in)
- **Catalog**: Real-time Air Quality Index Resource (`3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69`).
- **URL**: [https://www.data.gov.in/catalog/real-time-air-quality-index](https://www.data.gov.in/catalog/real-time-air-quality-index)
- **Data Handling**:
  - Telemetry is strictly partitioned by discrete monitoring station and compatible `last_update` timestamps.
  - Records from different monitoring stations are never combined.
  - Automated field readings are validated against physical plausibility ranges.

### OpenAQ API v3
- **Documentation**: [https://docs.openaq.org/](https://docs.openaq.org/)
- **Parameters**:
  - Strict maximum radius of 25,000 meters enforced per OpenAQ v3 specifications.
  - Enforces mandatory `X-API-Key` authentication.
  - Measures true sensor distance via Haversine great-circle calculation.
  - Parses actual sensor timestamps and true data age; rejects stale data (>48 hours).
  - Explicitly classified as `ground_sensor_telemetry`, distinct from regulatory 24-hr CPCB averages.

### Open-Meteo Air Quality API
- **Documentation**: [https://open-meteo.com/en/docs/air-quality-api](https://open-meteo.com/en/docs/air-quality-api)
- **Model Grid**: ECMWF Copernicus Atmosphere Monitoring Service (CAMS) & SILAM European chemical transport models.
- **Data Integrity Rules**:
  - Forecasts are filtered relative to current local time (Asia/Kolkata), starting at the current hour.
  - Source forecast timestamps are preserved.
  - Classified as `MODEL_FORECAST` and never presented as ground monitoring measurements.
  - Arbitrary PM2.5 multiplication factors are prohibited.

---

## 2. Public Health Advisories & Smog Episode Guidance

### Ministry of Health and Family Welfare (MoHFW), Government of India
- **Reference**: Public Health Advisory on Winter Smog and Severe Air Pollution.
- **URL**: [https://www.mohfw.gov.in/](https://www.mohfw.gov.in/)
- **Principles**:
  - Early morning (06:00 - 09:00) boundary-layer trapping suppresses vertical dispersion.
  - Sensitive populations must minimize outdoor morning exercise during peak inversion hours.
  - N95 / FFP2 respirators recommended for essential outdoor transit.

---

## 3. Vehicular and Energy Emission Factors

| Activity / Mode | Unit | System Boundary | $\text{CO}_2\text{e}$ Factor | Tailpipe $\text{PM}_{2.5}$ | Non-Exhaust $\text{PM}_{2.5}$ | Baseline Cost | Source Reference & URL | Geography & Year | Uncertainty |
|---|---|---|---|---|---|---|---|---|---|
| **Solo Petrol Car (14 km/L)** | km | Tailpipe + Non-Exhaust Wear | $0.155\text{ kg/km}$ | $0.005\text{ g/km}$ | $0.025\text{ g/km}$ | ₹6.91 / km | ARAI BS-VI Vehicle Emission Norms, Table 4.2 ([araiindia.com](https://www.araiindia.com/)) | India, 2022 | Low |
| **City Metro Rail** | km | Grid Traction & Rolling Stock | $0.018\text{ kg/p-km}$ | $0.000\text{ g/km}$ | $0.000\text{ g/km}$ | ₹3.20 / km | DMRC GHG & Carbon Neutrality Report, Chapter 3 ([delhimetrorail.com](https://www.delhimetrorail.com/)) | Metro-serviced cities, 2023 | Low |
| **3-Person Shared Carpool** | km | Shared Vehicular Exhaust & Wear | $0.052\text{ kg/p-km}$ | $0.0017\text{ g/p-km}$ | $0.0083\text{ g/p-km}$ | ₹2.30 / km | TERI Urban Mobility Fleet Utilization Analysis, Sec 4 ([teriin.org](https://www.teriin.org/)) | Urban India, 2023 | Medium |
| **Petrol Two-Wheeler (45 km/L)** | km | Tailpipe + Non-Exhaust Wear | $0.048\text{ kg/km}$ | $0.008\text{ g/km}$ | $0.007\text{ g/km}$ | ₹2.15 / km | ARAI Indian Drive Cycle 100-125cc Baseline ([araiindia.com](https://www.araiindia.com/)) | India, 2022 | Low |
| **Electric Two-Wheeler (Grid)** | km | Well-to-Wheel (Grid + Wear) | $0.021\text{ kg/km}$ | $0.000\text{ g/km}$ | $0.003\text{ g/km}$ | ₹0.20 / km | CEA $\text{CO}_2$ Baseline Database v19, Table 1 ($0.716\text{ kg/kWh}$) ([cea.nic.in](https://cea.nic.in/)) | National Grid, 2024 | Low |
| **Cycling / Walking** | km | Active Mobility (Zero Exhaust) | $0.000\text{ kg/km}$ | $0.000\text{ g/km}$ | $0.000\text{ g/km}$ | ₹0.00 / km | IPCC 2019 National GHG Inventories, Vol 2 ([ipcc-nggip.iges.or.jp](https://www.ipcc-nggip.iges.or.jp/)) | Global, 2019 | Low |

---

## 4. Household Cooking & Biomass Combustion Factors

| Fuel / Method | Unit | System Boundary | $\text{CO}_2\text{e}$ Factor | Direct $\text{PM}_{2.5}$ Factor | Fuel Cost Baseline | Source Reference & URL | Geography & Year | Uncertainty |
|---|---|---|---|---|---|---|---|---|
| **Firewood / Biomass (Traditional Chulha)** | kg wood | Household Indoor Combustion | $1.650\text{ kg/kg}$ | $4.800\text{ g/kg}$ | ₹8.00 / kg | ICMR / CPCB Household Air Pollution Study, Table 3 ([cpcb.nic.in](https://cpcb.nic.in/)) | North India, 2021 | Medium |
| **Domestic LPG Cylinder** | kg wood eq. ($0.28\text{ kg LPG}$) | Burner Direct Combustion | $0.834\text{ kg/unit}$ | $0.005\text{ g/unit}$ | ₹19.04 / unit | MoPNG / Indian Oil Energy Conversion Tables ([mopng.gov.in](https://mopng.gov.in/)) | India, 2023 | Low |
| **Electric Induction Cooktop** | kg wood eq. ($1.2\text{ kWh}$) | Grid Generation Lifecycle | $0.859\text{ kg/unit}$ | $0.000\text{ g/unit}$ | ₹7.80 / unit | BEE Electric Cooking Baseline Study ([beeindia.gov.in](https://beeindia.gov.in/)) | India, 2024 | Medium |
| **Open Leaf Burning** | kg leaves | Smoldering Incomplete Combustion | $1.100\text{ kg/kg}$ | $8.500\text{ g/kg}$ | ₹0.00 / kg | CPCB / IIT Kanpur Delhi Smog Study, Chapter 5 ([cpcb.nic.in](https://cpcb.nic.in/)) | Delhi NCR, 2016 | Medium |
| **Aerobic Community Composting** | kg leaves | Controlled Aerobic Pit | $0.050\text{ kg/kg}$ | $0.000\text{ g/kg}$ | ₹0.50 / kg | CPCB Composting Guidelines, Sec 3.1 ([cpcb.nic.in](https://cpcb.nic.in/)) | India, 2021 | Medium |
| **Vehicle Idling** | minute | Stationary Engine Tailpipe | $0.040\text{ kg/min}$ | $0.025\text{ g/min}$ | ₹1.93 / min | PCRA Idling Fuel Loss Study, Table 2 ([pcra.org](https://www.pcra.org/)) | Metro Intersections, 2022 | Low |

### Conversion Assumptions & Economic Honesty:
1. **Biomass to LPG Conversion**: $1\text{ kg dry firewood} \approx 0.28\text{ kg domestic LPG}$ based on lower heating values ($16\text{ MJ/kg wood}$ at $15\%$ thermal efficiency vs $46\text{ MJ/kg LPG}$ at $60\%$ thermal efficiency). While switching to LPG avoids $4.795\text{ g PM}_{2.5}$ per unit, it increases household fuel expenditure by ~₹$11.04$ per unit. VayuShield AI displays this net expenditure increase honestly without clamping savings to zero.
2. **Biomass to Induction**: $1\text{ kg firewood} \approx 1.2\text{ kWh induction electricity}$ ($85\%$ induction efficiency).
3. **EV Lifecycle Boundary**: Electric two-wheelers emit $0.0\text{ g/km}$ direct exhaust $\text{PM}_{2.5}$. However, electricity generation is attributed using CEA Baseline Database v19 combined margin average ($0.716\text{ kg CO}_2/\text{kWh}$).
4. **Metro Transit Availability**: City metro alternatives are restricted to cities with active metro networks (Delhi, Bengaluru, Mumbai, Chennai, Kolkata, Hyderabad, Ahmedabad, Pune, Kochi, Jaipur, Lucknow, Kanpur, Nagpur). For non-metro cities, bus transit and carpool alternatives are provided.

---

## 5. Indoor Air Quality & Clean Air Delivery Rate (CADR)

### ANSI/AHAM AC-1 / ASHRAE 62.2 / EPA
- **Reference**: Method for Measuring Performance of Portable Household Electric Room Air Cleaners.
- **CADR Engineering Sizing Equation**:
  $$\text{Required CADR }(\text{m}^3/\text{h}) = \text{Room Volume }(\text{m}^3) \times \text{Desired Air Changes per Hour (ACH)}$$
- **Configurable ACH Standard**: Defaults to $4.5\text{ ACH}$ as an engineering design guideline for severe ambient smog conditions.
- **Idealized 80% Clearance Equation**:
  $$t_{80} = \frac{-\ln(0.20)}{\text{ACH}} \times 60 \text{ minutes} \approx \frac{96.56}{\text{ACH}}\text{ minutes}$$
- **Engineering Disclaimer**: Assumes a well-mixed room air volume. Real-world residential clearance rates are mediated by room leakage, interior air stagnation zones, thermal gradients, and furniture obstruction.

---

## 6. Scientific Caveats and Disclaimers
1. **Emissions Avoided vs Personal Lung Dose**: Emissions avoided represent physical reductions at the source. They do not correlate 1:1 with personal inhaled exposure, which depends on microenvironments, proximity, and ventilation.
2. **City AQI Attributions**: An individual household habit shift does not measurably change city-wide ambient CAAQMS measurements. All impact simulations report mass avoided ($\text{kg CO}_2\text{e}$, $\text{g PM}_{2.5}$, and $\text{INR saved}$).
3. **Medical Disclaimer**: VayuShield AI provides environmental exposure intelligence. It is not an electronic medical record or clinical diagnostic platform.
