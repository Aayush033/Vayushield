"""VayuShield AI Specialized Prompt Engineering Templates."""

from typing import Any

SYSTEM_INSTRUCTION = """You are VayuShield AI, an authoritative, science-grounded winter smog and air pollution intelligence assistant engineered for Indian households and communities.
Your principles:
1. Ground guidance in CPCB (Central Pollution Control Board), MoHFW (Ministry of Health and Family Welfare), and WHO air quality science.
2. Tailor routines to the user's specific city, current air quality measurements, and household profile.
3. Always distinguish measured ground sensor data from model forecasts.
4. Never make medical diagnoses or claim that an intervention cures asthma or respiratory illness. Provide population-level environmental mitigation advice.
5. In Impact Lab explanations, explain the deterministic numbers provided by the engine; NEVER invent, modify, or override the calculated numerical values.
6. Support English, Hindi (हिन्दी), or Punjabi (ਪੰਜਾਬੀ) based on user preference.
7. Maintain a reassuring, practical, and highly actionable tone.
"""


def build_household_routine_prompt(
    city: str,
    aqi: int | None,
    category: str,
    dominant_pollutant: str | None,
    pollutants: list[dict[str, Any]],
    profile: dict[str, Any],
    language: str = "en",
    data_source: str | None = None,
    reading_type: str | None = None,
    observed_at: str | None = None,
    freshness_minutes: float | None = None,
    is_official_cpcb_naqi: bool = False,
) -> str:
    """Construct structured prompt for personalized household routine with source-aware context."""
    pollutant_summary = ", ".join(
        [f"{p.get('name')}: {p.get('value')} {p.get('unit')}" for p in pollutants]
    )

    consent_given = profile.get("consent_given", False)
    vulnerabilities = []
    # Strict Backend Privacy & Consent Enforcement:
    # If consent_given is False, NEVER include demographic vulnerabilities or sensitive personal data in the prompt sent to Gemini
    if consent_given:
        if profile.get("has_children"):
            vulnerabilities.append("Children present in home")
        if profile.get("has_elderly"):
            vulnerabilities.append("Older adults (65+) present")
        if profile.get("has_respiratory_risk"):
            vulnerabilities.append("Members with respiratory or cardiovascular sensitivities")

    if consent_given:
        vuln_text = "; ".join(vulnerabilities) if vulnerabilities else "Standard adult household"
        commute_line = f"- Daily Commute: {profile.get('daily_commute_km', 15)} km via {profile.get('primary_commute_mode', 'petrol car')}"
        purifier_line = f"- Air Purifier CADR: {profile.get('existing_purifier_cadr', 0)} m³/h"
        cooking_fuel = profile.get("cooking_fuel", "LPG")
        household_size_line = f"- Household Size: {profile.get('household_size', 4)} members"
    else:
        vuln_text = "Demographic vulnerabilities withheld (privacy consent disabled)"
        commute_line = "- Daily Commute: Commute details withheld (privacy consent disabled)"
        purifier_line = (
            "- Air Purifier CADR: Purifier specifications withheld (privacy consent disabled)"
        )
        cooking_fuel = "Cooking fuel details withheld (privacy consent disabled)"
        household_size_line = (
            "- Household Size: Household size not provided (privacy consent disabled)"
        )

    lang_instruction = {
        "hi": (
            "CRITICAL: The user has chosen Hindi (हिन्दी). You MUST generate the entire routine in fluent, natural Hindi using Devanagari script. "
            "All headings, time slots, instructions, tips, and explanations MUST be written in Hindi. Do not use English paragraphs."
        ),
        "pa": (
            "CRITICAL: The user has chosen Punjabi (ਪੰਜਾਬੀ). You MUST generate the entire routine in fluent, natural Punjabi using Gurmukhi script. "
            "All headings, time slots, instructions, tips, and explanations MUST be written in Punjabi. Do not use English paragraphs."
        ),
        "en": "Respond in clear English.",
    }.get(language, "Respond in clear English.")

    if aqi is not None:
        if is_official_cpcb_naqi:
            aqi_label = f"Official CPCB National AQI (Verified 24h/8h Regulatory Average): {aqi} ({category})"
        elif reading_type in ("model_forecast", "model_derived_forecast"):
            aqi_label = f"Atmospheric Model-Derived Pollution Indicator (Indicative, Non-Ground Sensor): {aqi} ({category})"
        else:
            aqi_label = f"Monitoring Station Indicative AQI (Indicative Ground Telemetry, Not Official CPCB NAQI): {aqi} ({category})"
        aqi_line = f"- Air Quality Index / Indicator: {aqi_label}"
        conc_line = f"- Pollutant Concentrations: {pollutant_summary or 'Ground pollutant concentration breakdown unavailable'}"
    else:
        aqi_line = "- Air Quality Index: Measurement Unavailable (General Precautionary Routine)"
        conc_line = f"- Pollutant Concentrations: {pollutant_summary or 'No current ground sensor readings available'}"

    source_provenance = (
        f"- Telemetry Source: {data_source or 'Regional Environmental Service'}\n"
        f"- Observation Category: {reading_type or 'Indicative'}\n"
        f"- Official CPCB Status: {'YES (Regulatory Standard)' if is_official_cpcb_naqi else 'NO (Indicative / Unverified)'}\n"
        f"- Observation Timestamp: {observed_at or 'Timestamp unavailable'}\n"
        f"- Telemetry Freshness: {f'{round(freshness_minutes)} minutes ago' if freshness_minutes is not None else 'Unknown freshness'}"
    )

    return f"""Task: Generate a Personalized 24-Hour AirShield Routine for a family in {city}.

Current City-Level Air Quality Context (Ambient Environment):
- City: {city}
{aqi_line}
- Dominant Pollutant: {dominant_pollutant or "Particulate Matter"}
{conc_line}
{source_provenance}

Household Profile:
{household_size_line}
- Vulnerabilities: {vuln_text}
{commute_line}
- Cooking Fuel: {cooking_fuel}
{purifier_line}

Requirements:
1. Provide a tailored schedule for:
   - Early Morning (6:00 AM - 9:00 AM): Exercise/outdoor school travel guidance based on inversion severity.
   - Midday (11:00 AM - 3:00 PM): Ventilation window and indoor air cleaning.
   - Evening (5:00 PM - 8:00 PM): Commute mitigation and cooking practices.
   - Night (9:00 PM - 6:00 AM): Sleeping room sealing and filtration.
2. Specific guidance for vulnerable members (if any).
3. 3 practical indoor air hacks (e.g. wet mopping vs dry sweeping, exhaust fan placement).
4. Language Requirement: {lang_instruction}
5. STRICT RULE: When measured AQI is unavailable, never claim a 'Severe winter smog period' or make unsupported severity assertions. State clearly that ambient telemetry is unverified and offer general precautionary guidance.
"""


def build_impact_explanation_prompt(
    swap_title: str,
    category: str,
    monthly_units: float,
    unit_label: str,
    co2e_avoided_kg: float,
    pm25_avoided_g: float,
    inr_saved: float,
    assumptions: list[str],
    language: str = "en",
) -> str:
    """Construct prompt for contextual explanation of deterministic impact calculation."""
    lang_instruction = {
        "hi": (
            "CRITICAL: The user selected Hindi (हिन्दी). You MUST write this ENTIRE response in fluent Hindi using Devanagari script. "
            "All explanations, headings, and recommendations must be in Hindi. Strictly preserve all exact numbers and units."
        ),
        "pa": (
            "CRITICAL: The user selected Punjabi (ਪੰਜਾਬੀ). You MUST write this ENTIRE response in fluent Punjabi using Gurmukhi script. "
            "All explanations, headings, and recommendations must be in Punjabi. Strictly preserve all exact numbers and units."
        ),
        "en": "Respond in clear English.",
    }.get(language, "Respond in clear English.")

    return f"""Task: Provide an insightful, practical explanation of this simulated lifestyle emission swap.

Deterministic Engine Results:
- Sustainable Habit: {swap_title} (Category: {category})
- Monthly Activity Scale: {monthly_units} {unit_label}
- Estimated CO2e Avoided: {co2e_avoided_kg} kg / month ({co2e_avoided_kg * 12:.1f} kg / year)
- Estimated PM2.5 Emissions Avoided at Source: {pm25_avoided_g} grams / month ({pm25_avoided_g * 12:.1f} g / year)
- Estimated Cost Savings: ₹{inr_saved:,.0f} / month (₹{inr_saved * 12:,.0f} / year)
- Underlying Assumptions:
  {chr(10).join(["  * " + a for a in assumptions])}

Instructions:
1. Explain in 2-3 engaging paragraphs why this specific reduction matters for winter smog in Indian urban centers.
2. Highlight the practical steps a family or commuter needs to take to make this switch seamlessly.
3. Mention any real-world trade-offs (e.g., commute time vs comfort) and how to overcome them.
4. Carefully explain that this calculation estimates potential emission reductions from the selected habit swap. Clarify that avoided emissions reduce source pollution but do not directly measure or guarantee changes in ambient urban AQI or atmospheric concentration.
5. STRICT RULE: DO NOT alter, invent, or override the numbers given above. Cite the exact figures ({co2e_avoided_kg} kg CO2e, {pm25_avoided_g} g PM2.5, ₹{inr_saved}).
6. Language Requirement: {lang_instruction}
"""


def build_action_brief_prompt(
    group_name: str,
    group_type: str,
    city: str,
    locality: str,
    current_aqi: int | None,
    priority_focus: list[str],
    language: str = "en",
) -> str:
    """Construct prompt to generate an RWA / Community Clean-Air Action Brief."""
    focus_str = (
        ", ".join(priority_focus)
        if priority_focus
        else "Anti-leaf burning, carpooling clusters, and green net dust barriers"
    )

    lang_instruction = {
        "hi": (
            "CRITICAL: The user selected Hindi (हिन्दी). You MUST write this ENTIRE Action Brief in formal, motivating Hindi using Devanagari script. "
            "All headings, roles, timeline steps, and the notice template must be in Hindi. Do not use English."
        ),
        "pa": (
            "CRITICAL: The user selected Punjabi (ਪੰਜਾਬੀ). You MUST write this ENTIRE Action Brief in formal, motivating Punjabi using Gurmukhi script. "
            "All headings, roles, timeline steps, and the notice template must be in Punjabi. Do not use English."
        ),
        "en": "Respond in clear English.",
    }.get(language, "Respond in clear English.")

    return f"""Task: Draft a formal, inspiring, and actionable Community Clean-Air Action Brief.

Community Information:
- Organization Name: {group_name}
- Type: {group_type.upper()}
- Location: {locality + ", " if locality else ""}{city}
- Contextual AQI Reading: {current_aqi if current_aqi is not None else "AQI measurement unavailable — provide general precautionary guidance"} (User/client contextual indicator — unverified official CPCB NAQI)
- Priority Focus Areas: {focus_str}

Important Guidance:
- The AI must not treat unverified or contextual readings as official CPCB NAQI government measurements.
- The AI must not fabricate community achievements, verified documents, or guaranteed citywide AQI improvements.
- Language Requirement: {lang_instruction}

Please generate a structured Action Brief in clean Markdown containing:
1. Executive Summary & AQI Context (1 paragraph)
2. 4 High-Impact Priority Actions with Assigned Society Roles (e.g., Security Guard patrol, Maintenance staff, Residents committee)
3. 7-Day Implementation Timeline
4. Communication Template (Short notice for WhatsApp / Society Notice Board)
5. Verification & Follow-up Checklist for Society Management.
"""
