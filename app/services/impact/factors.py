"""VayuShield AI Environmental Factors & Habit Swap Registries.

Rigorous environmental methodology:
- Explicit source document citation, section/table reference, and accessible URL.
- Transparent factor units and defined system boundaries.
- Separation of direct local tailpipe emissions from non-exhaust and grid lifecycle emissions.
- Electric vehicle emissions account for Indian grid electricity generation (CEA Baseline v19).
- Mass transit (Metro) cost assumptions are scoped to cities with active metro infrastructure.
- Uncertainty levels justified by measurement quality.
"""

from typing import Any

from app.schemas.impact import HabitCategory, HabitSwapDefinition, UncertaintyLevel

# Benchmark Indian Energy & Fuel Costs (Source: Indian Oil Corporation / State Discoms 2024-2026)
BENCHMARK_COSTS = {
    "petrol_per_litre": 96.72,  # INR / Litre (Delhi NCR standard retail price)
    "diesel_per_litre": 89.62,  # INR / Litre
    "cng_per_kg": 75.09,  # INR / Kg
    "electricity_per_kwh": 6.50,  # INR / kWh (Residential domestic slab average)
    "metro_fare_per_km": 3.20,  # INR / Passenger-km (DMRC smartcard average passenger-km)
    "bus_fare_per_km": 1.50,  # INR / Passenger-km (State transport average)
    "lpg_per_kg": 68.0,  # INR / Kg (~₹965 per 14.2 kg domestic subsidized cylinder)
    "firewood_per_kg": 8.0,  # INR / Kg (Peri-urban fuel market survey estimate)
}

# Verified Emission Factors Registry
# System boundaries:
# - "tailpipe_direct": Direct combustion exhaust released at point of use.
# - "well_to_wheel": Fuel extraction, refining, grid generation, and tailpipe combustion.
# - "lifecycle_combustion": Complete direct releases including smoldering incomplete combustion gases.
EMISSION_FACTORS: dict[str, dict[str, Any]] = {
    # Transport (Unit = km travelled)
    "solo_petrol_car": {
        "unit": "km",
        "co2e_kg": 0.155,  # ~155 g CO2e / km (ARAI BS-VI average ~14 km/L, 2.17 kg CO2/L petrol)
        "pm25_g": 0.030,  # 0.005 g tailpipe + 0.025 g non-exhaust (brake/tire dust & resuspension)
        "tailpipe_pm25_g": 0.005,
        "non_exhaust_pm25_g": 0.025,
        "cost_inr": 6.91,  # ₹96.72 / 14 km/L
        "system_boundary": "tailpipe_and_non_exhaust_wear",
        "source": "Automotive Research Association of India (ARAI) BS-VI Vehicular Emission Norms",
        "section": "Table 4.2 - Passenger Vehicle Fleet Average Emission Rates",
        "geography": "India (National Standard)",
        "year": 2022,
        "url": "https://www.araiindia.com/",
        "uncertainty": UncertaintyLevel.LOW,
    },
    "metro_rail": {
        "unit": "km",
        "co2e_kg": 0.018,  # ~18 g CO2e / passenger-km (DMRC grid electric traction baseline)
        "pm25_g": 0.001,  # 0.000 g direct tailpipe + 0.001 g non-exhaust (track wear & station resuspension)
        "tailpipe_pm25_g": 0.000,
        "non_exhaust_pm25_g": 0.001,  # Non-exhaust rail/track wear and tunnel dust resuspension
        "cost_inr": 3.20,  # DMRC smartcard average passenger-km fare (Delhi NCR baseline)
        "system_boundary": "direct_tailpipe_and_non_exhaust_wear",
        "source": "Delhi Metro Rail Corporation (DMRC) Greenhouse Gas Inventory & Carbon Neutrality Report",
        "section": "Chapter 3: Specific Energy Consumption & Passenger-km Carbon Intensity",
        "geography": "Delhi NCR (DMRC Network)",
        "year": 2023,
        "url": "https://www.delhimetrorail.com/",
        "uncertainty": UncertaintyLevel.LOW,
    },
    "carpool_3person": {
        "unit": "km",
        "co2e_kg": 0.052,  # Solo petrol car divided among 3 riders (0.155 / 3)
        "pm25_g": 0.010,  # 0.030 / 3
        "tailpipe_pm25_g": 0.0017,
        "non_exhaust_pm25_g": 0.0083,
        "cost_inr": 2.30,  # Fuel cost split among 3 riders
        "system_boundary": "tailpipe_and_non_exhaust_wear_shared",
        "source": "TERI / MoEFCC Urban Mobility Fleet Utilization & Shared Transit Analysis",
        "section": "Section 4: Ride-Sharing Emission Allocation Methodology",
        "geography": "Urban India",
        "year": 2023,
        "url": "https://www.teriin.org/",
        "uncertainty": UncertaintyLevel.MEDIUM,
    },
    "petrol_two_wheeler": {
        "unit": "km",
        "co2e_kg": 0.048,  # ~48 g CO2e / km (~45 km/L petrol)
        "pm25_g": 0.015,  # 0.008 g tailpipe + 0.007 g non-exhaust
        "tailpipe_pm25_g": 0.008,
        "non_exhaust_pm25_g": 0.007,
        "cost_inr": 2.15,  # ₹96.72 / 45 km/L
        "system_boundary": "tailpipe_and_non_exhaust_wear",
        "source": "ARAI Indian Drive Cycle Emissions for Two-Wheelers (BS-VI)",
        "section": "Table 2: 100-125cc Scooter Baseline Emission Factors",
        "geography": "India (National Standard)",
        "year": 2022,
        "url": "https://www.araiindia.com/",
        "uncertainty": UncertaintyLevel.LOW,
    },
    "electric_two_wheeler": {
        "unit": "km",
        "co2e_kg": 0.021,  # 0.030 kWh/km * 0.716 kg CO2/kWh grid baseline (CEA Baseline v19)
        "pm25_g": 0.003,  # 0.000 g tailpipe; ~0.003 g brake/tire wear
        "tailpipe_pm25_g": 0.000,
        "non_exhaust_pm25_g": 0.003,
        "cost_inr": 0.20,  # 0.030 kWh * ₹6.50/kWh
        "system_boundary": "well_to_wheel_grid_and_non_exhaust",
        "source": "Central Electricity Authority (CEA) CO2 Baseline Database v19 & BEE EV Assessment",
        "section": "User Guide Version 19.0, Combined Margin National Grid Baseline (Table 1)",
        "geography": "India (National Grid Average)",
        "year": 2024,
        "url": "https://cea.nic.in/",
        "uncertainty": UncertaintyLevel.LOW,
    },
    "cycling_walking": {
        "unit": "km",
        "co2e_kg": 0.000,
        "pm25_g": 0.000,
        "tailpipe_pm25_g": 0.000,
        "non_exhaust_pm25_g": 0.000,
        "cost_inr": 0.00,
        "system_boundary": "active_mobility_zero_combustion",
        "source": "IPCC Guidelines for National Greenhouse Gas Inventories",
        "section": "Volume 2: Energy, Chapter 3: Mobile Combustion",
        "geography": "Global Baseline",
        "year": 2019,
        "url": "https://www.ipcc-nggip.iges.or.jp/",
        "uncertainty": UncertaintyLevel.LOW,
    },
    # Cooking & Heating (Unit = kg firewood equivalent replaced)
    "biomass_cooking": {
        "unit": "kg_wood",
        "co2e_kg": 1.650,  # Direct combustion CO2 + incomplete combustion CH4/N2O
        "pm25_g": 4.800,  # Traditional chulha emits ~4.8 g PM2.5 per kg wood burned
        "tailpipe_pm25_g": 4.800,
        "non_exhaust_pm25_g": 0.000,
        "cost_inr": 8.00,  # ₹8 per kg firewood retail purchase price
        "system_boundary": "household_indoor_combustion",
        "source": "Indian Council of Medical Research (ICMR) & CPCB Household Air Pollution Study",
        "section": "Table 3: Emission Factors of Solid Cooking Fuels in Rural & Peri-Urban India",
        "geography": "North India",
        "year": 2021,
        "url": "https://cpcb.nic.in/",
        "uncertainty": UncertaintyLevel.MEDIUM,
    },
    "lpg_cooking": {
        "unit": "kg_wood_equivalent",  # Thermal equivalent: 1 kg wood ≈ 0.28 kg domestic LPG
        "co2e_kg": 0.834,  # 0.28 kg LPG * 2.98 kg CO2/kg LPG
        "pm25_g": 0.005,  # Negligible particulate release (0.005 g / 0.28 kg LPG)
        "tailpipe_pm25_g": 0.005,
        "non_exhaust_pm25_g": 0.000,
        "cost_inr": 19.04,  # 0.28 kg LPG * ₹68.0/kg LPG (Note: Higher financial cost than firewood)
        "system_boundary": "burner_direct_combustion",
        "source": "Ministry of Petroleum and Natural Gas (MoPNG) Energy Equivalents & CPCB",
        "section": "Clean Cooking Fuels Energy Conversion Tables",
        "geography": "India",
        "year": 2023,
        "url": "https://mopng.gov.in/",
        "uncertainty": UncertaintyLevel.LOW,
    },
    "induction_cooking": {
        "unit": "kwh_equivalent",  # Thermal equivalent: 1 kg wood ≈ 1.2 kWh induction electric
        "co2e_kg": 0.859,  # 1.2 kWh * 0.716 kg CO2/kWh national grid baseline
        "pm25_g": 0.000,  # Zero indoor combustion particulate release
        "tailpipe_pm25_g": 0.000,
        "non_exhaust_pm25_g": 0.000,
        "cost_inr": 7.80,  # 1.2 kWh * ₹6.50/kWh domestic electricity
        "system_boundary": "grid_generation_lifecycle",
        "source": "Bureau of Energy Efficiency (BEE) Electric Cooking Baseline Study",
        "section": "Technical Report: Induction Cookstove Thermal Efficiency & Grid Emissions",
        "geography": "India",
        "year": 2024,
        "url": "https://beeindia.gov.in/",
        "uncertainty": UncertaintyLevel.MEDIUM,
    },
    # Waste Management (Unit = kg dry leaves batch)
    "open_burning_leaves": {
        "unit": "kg_leaves",
        "co2e_kg": 1.100,  # Low-temperature smoldering incomplete combustion (CO2, CH4, N2O)
        "pm25_g": 8.500,  # Smoldering horticultural leaf waste ~8.5 g PM2.5 / kg dry leaves
        "tailpipe_pm25_g": 8.500,
        "non_exhaust_pm25_g": 0.000,
        "cost_inr": 0.00,
        "system_boundary": "open_ground_smoldering",
        "source": "CPCB / IIT Kanpur Comprehensive Study on Air Pollution and Smog in Delhi",
        "section": "Chapter 5: Open Waste and Biomass Burning Emission Inventory",
        "geography": "Delhi NCR",
        "year": 2016,
        "url": "https://cpcb.nic.in/",
        "uncertainty": UncertaintyLevel.MEDIUM,
    },
    "society_composting": {
        "unit": "kg_leaves",
        "co2e_kg": 0.050,  # Controlled aerobic composting minimal methane leakage
        "pm25_g": 0.000,  # Zero open combustion particulates
        "tailpipe_pm25_g": 0.000,
        "non_exhaust_pm25_g": 0.000,
        "cost_inr": 0.50,  # Community pit maintenance & microbial inoculant cost per kg
        "system_boundary": "aerobic_composting_facility",
        "source": "CPCB Guidelines on Environmental Management of Composting Facilities",
        "section": "Section 3.1: Fugitive Emissions and Carbon Balance in Aerobic Pits",
        "geography": "India",
        "year": 2021,
        "url": "https://cpcb.nic.in/",
        "uncertainty": UncertaintyLevel.MEDIUM,
    },
    # Idling Reduction (Unit = minute of vehicle idling avoided)
    "vehicle_idling": {
        "unit": "minute",
        "co2e_kg": 0.040,  # ~0.040 kg CO2e / min (Petrol car idles at ~1.2 L/hour)
        "pm25_g": 0.025,  # Inefficient low-RPM combustion generates ~0.025 g PM2.5 / min
        "tailpipe_pm25_g": 0.025,
        "non_exhaust_pm25_g": 0.000,
        "cost_inr": 1.93,  # (1.2 L / 60 min) * ₹96.72 / L
        "system_boundary": "stationary_vehicle_idling_tailpipe",
        "source": "Petroleum Conservation Research Association (PCRA) Idling Fuel Loss Study",
        "section": "Traffic Intersection Fuel Consumption Assessment, Table 2",
        "geography": "Major Indian Metropolitan Intersections",
        "year": 2022,
        "url": "https://www.pcra.org/",
        "uncertainty": UncertaintyLevel.LOW,
    },
    "engine_off": {
        "unit": "minute",
        "co2e_kg": 0.000,
        "pm25_g": 0.000,
        "tailpipe_pm25_g": 0.000,
        "non_exhaust_pm25_g": 0.000,
        "cost_inr": 0.00,
        "system_boundary": "engine_shutdown_zero_emission",
        "source": "PCRA Green Traffic Signal Campaign Documentation",
        "section": "Idle-Stop Fuel Savings Validation",
        "geography": "India",
        "year": 2022,
        "url": "https://www.pcra.org/",
        "uncertainty": UncertaintyLevel.LOW,
    },
}

# Supported Indian cities with active operational metro rail infrastructure
CITIES_WITH_METRO = [
    "Delhi",
    "Noida",
    "Gurugram",
    "Ghaziabad",
    "Faridabad",
    "Bengaluru",
    "Mumbai",
    "Chennai",
    "Kolkata",
    "Hyderabad",
    "Ahmedabad",
    "Pune",
    "Kochi",
    "Jaipur",
    "Lucknow",
    "Kanpur",
    "Nagpur",
]

# Structured Habit Swap Registry
HABIT_SWAP_REGISTRY: dict[str, HabitSwapDefinition] = {
    "car_to_metro": HabitSwapDefinition(
        swap_id="car_to_metro",
        category=HabitCategory.TRANSPORT,
        title="Solo Petrol Car to Metro Rail",
        description="Shift daily solo car commute to city metro rail system (available in metro-serviced cities).",
        baseline_id="solo_petrol_car",
        baseline_name="Solo Petrol Car (14 km/L)",
        alternative_id="metro_rail",
        alternative_name="City Metro Rail Transit",
        unit_label="km per month",
        default_monthly_units=400.0,
        source_citation="ARAI BS-VI Vehicular Factors & DMRC GHG Report 2023",
        source_year=2023,
        source_url="https://www.delhimetrorail.com/",
        uncertainty=UncertaintyLevel.LOW,
        system_boundary="tailpipe_exhaust_vs_grid_traction",
        applicable_cities=CITIES_WITH_METRO,
    ),
    "car_to_carpool": HabitSwapDefinition(
        swap_id="car_to_carpool",
        category=HabitCategory.TRANSPORT,
        title="Solo Car Commute to 3-Person Carpool",
        description="Coordinate rides with neighbours or colleagues in a 3-person carpool cluster.",
        baseline_id="solo_petrol_car",
        baseline_name="Solo Petrol Car Commute",
        alternative_id="carpool_3person",
        alternative_name="3-Person Shared Carpool",
        unit_label="km per month",
        default_monthly_units=400.0,
        source_citation="TERI / MoEFCC Urban Mobility Fleet Utilization Analysis",
        source_year=2023,
        source_url="https://www.teriin.org/",
        uncertainty=UncertaintyLevel.MEDIUM,
        system_boundary="shared_vehicular_tailpipe_and_wear",
        applicable_cities=None,  # Applicable to all cities
    ),
    "two_wheeler_to_electric": HabitSwapDefinition(
        swap_id="two_wheeler_to_electric",
        category=HabitCategory.TRANSPORT,
        title="Petrol Scooter to Electric Two-Wheeler",
        description="Replace petrol scooter with high-efficiency electric two-wheeler charged from grid.",
        baseline_id="petrol_two_wheeler",
        baseline_name="Petrol Scooter (~45 km/L)",
        alternative_id="electric_two_wheeler",
        alternative_name="Electric Two-Wheeler (Grid-Charged)",
        unit_label="km per month",
        default_monthly_units=300.0,
        source_citation="ARAI / CEA India Baseline Database v19 (0.716 kg CO2/kWh)",
        source_year=2024,
        source_url="https://cea.nic.in/",
        uncertainty=UncertaintyLevel.LOW,
        system_boundary="tailpipe_vs_well_to_wheel_grid",
        applicable_cities=None,
    ),
    "car_to_cycling": HabitSwapDefinition(
        swap_id="car_to_cycling",
        category=HabitCategory.TRANSPORT,
        title="Short Car Trips (< 5 km) to Walking / Cycling",
        description="Eliminate short neighborhood cold-start car drives by cycling or walking.",
        baseline_id="solo_petrol_car",
        baseline_name="Short Car Trips",
        alternative_id="cycling_walking",
        alternative_name="Walking or Bicycle",
        unit_label="km per month",
        default_monthly_units=80.0,
        source_citation="ARAI BS-VI & IPCC 2019 National Inventory Guidelines",
        source_year=2022,
        source_url="https://www.araiindia.com/",
        uncertainty=UncertaintyLevel.LOW,
        system_boundary="tailpipe_exhaust_vs_zero_emission",
        applicable_cities=None,
    ),
    "biomass_to_lpg": HabitSwapDefinition(
        swap_id="biomass_to_lpg",
        category=HabitCategory.COOKING_HEATING,
        title="Wood / Dung Cooking to LPG Cylinder",
        description="Transition traditional chulha solid fuel combustion to clean domestic LPG cooking.",
        baseline_id="biomass_cooking",
        baseline_name="Biomass / Firewood Combustion",
        alternative_id="lpg_cooking",
        alternative_name="LPG Domestic Burner",
        unit_label="kg firewood replaced per month",
        default_monthly_units=60.0,  # ~2 kg wood/day
        source_citation="ICMR / CPCB Household Air Pollution Study & MoPNG",
        source_year=2023,
        source_url="https://cpcb.nic.in/",
        uncertainty=UncertaintyLevel.MEDIUM,
        system_boundary="indoor_combustion_emissions",
        applicable_cities=None,
    ),
    "biomass_to_induction": HabitSwapDefinition(
        swap_id="biomass_to_induction",
        category=HabitCategory.COOKING_HEATING,
        title="Biomass Cooking to Electric Induction Cooktop",
        description="Switch solid biomass combustion to zero-indoor-emission induction cooktop.",
        baseline_id="biomass_cooking",
        baseline_name="Biomass Solid Fuel",
        alternative_id="induction_cooking",
        alternative_name="Induction Cooktop (Grid Electric)",
        unit_label="kg firewood replaced per month",
        default_monthly_units=60.0,
        source_citation="Bureau of Energy Efficiency (BEE) Electric Cooking Baseline",
        source_year=2024,
        source_url="https://beeindia.gov.in/",
        uncertainty=UncertaintyLevel.MEDIUM,
        system_boundary="indoor_combustion_vs_grid_lifecycle",
        applicable_cities=None,
    ),
    "leaf_burning_to_compost": HabitSwapDefinition(
        swap_id="leaf_burning_to_compost",
        category=HabitCategory.WASTE,
        title="Stop Leaf & Garden Waste Burning to Society Composting",
        description="Collect fallen leaves and garden pruning for community composting instead of burning.",
        baseline_id="open_burning_leaves",
        baseline_name="Open Burning of Dry Leaves / Garden Waste",
        alternative_id="society_composting",
        alternative_name="Decentralized Aerobic Composting Pit",
        unit_label="kg dry leaves per month",
        default_monthly_units=50.0,
        source_citation="CPCB / IIT Kanpur Delhi Smog Study & Solid Waste Norms",
        source_year=2021,
        source_url="https://cpcb.nic.in/",
        uncertainty=UncertaintyLevel.MEDIUM,
        system_boundary="open_smoldering_vs_aerobic_pit",
        applicable_cities=None,
    ),
    "idling_reduction": HabitSwapDefinition(
        swap_id="idling_reduction",
        category=HabitCategory.HOUSEHOLD,
        title="Turn Engine Off at Long Signals (>15s) and School Drop-offs",
        description="Eliminate unnecessary vehicle engine idling during red traffic lights and waiting.",
        baseline_id="vehicle_idling",
        baseline_name="Engine Idling in Traffic",
        alternative_id="engine_off",
        alternative_name="Engine Switched Off",
        unit_label="minutes idling avoided per month",
        default_monthly_units=150.0,
        source_citation="Petroleum Conservation Research Association (PCRA) Idling Fuel Study",
        source_year=2022,
        source_url="https://www.pcra.org/",
        uncertainty=UncertaintyLevel.LOW,
        system_boundary="engine_idling_tailpipe",
        applicable_cities=None,
    ),
}
