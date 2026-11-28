"""VayuShield AI Household Clean Air Recommendation & Room CADR Engine."""

from app.schemas.air_quality import HourlyForecastRecord
from app.schemas.household import (
    RoomCleanAirResult,
    VentilationSlot,
)


class HouseholdRecommendationEngine:
    """Calculates deterministic room filtration requirements and evidence-based ventilation schedules."""

    @staticmethod
    def calculate_room_clean_air(
        length_m: float,
        width_m: float,
        height_m: float,
        existing_cadr: float = 0.0,
        target_ach: float = 4.5,
    ) -> RoomCleanAirResult:
        """Deterministic clean air delivery rate (CADR) & room filtration adequacy calculator.

        Assumes well-mixed room volume as an engineering baseline.
        Target ACH is configurable (defaults to 4.5 ACH as an engineering planning guideline for severe smog).
        """
        area = round(length_m * width_m, 2)
        volume = round(area * height_m, 2)

        recommended_ach = round(target_ach, 1)
        required_cadr = round(volume * recommended_ach, 1)

        achieved_ach = (
            round(existing_cadr / volume, 2) if (existing_cadr > 0 and volume > 0) else 0.0
        )

        if existing_cadr <= 0:
            adequacy = "No Purifier"
            time_to_80 = None
        elif achieved_ach >= recommended_ach:
            adequacy = "Adequate"
            # t80 = -ln(0.20) / ACH * 60 minutes = 96.56 / ACH
            time_to_80 = round(96.56 / achieved_ach, 1)
        elif achieved_ach >= 2.5:
            adequacy = "Marginal"
            time_to_80 = round(96.56 / achieved_ach, 1)
        else:
            adequacy = "Undersized"
            time_to_80 = round(96.56 / achieved_ach, 1)

        assumptions = [
            f"Room Dimensions: {length_m:.1f}m × {width_m:.1f}m × {height_m:.1f}m (Floor Area: {area:.1f} m², Volume: {volume:.1f} m³).",
            f"Target Air Changes per Hour (ACH): {recommended_ach} ACH configurable engineering assumption for winter particulate reduction.",
            f"Required CADR for room volume: {required_cadr:.1f} m³/h.",
            "Performance Note: The idealised 80% clearance formula assumes an ideal, completely well-mixed room air volume and does not guarantee actual household performance under real-world air currents, room leakage, and furniture obstructions.",
        ]

        safety_guidelines = [
            "Use mechanical HEPA (H13/True HEPA) and activated carbon filters only; avoid unverified ozone or ionizer generators that produce secondary indoor oxidants.",
            "Inspect pre-filter mesh bi-weekly; vacuum gently without water washing unless manufacturer specifies washable.",
            "Place air purifier at least 30 cm away from walls for unobstructed 360-degree intake circulation.",
            "DIY Box Fan (Corsi-Rosenthal) Note: Use only thermally protected motor fans (UL/CE listed) to prevent motor overheating when fitted with MERV-13 filters.",
        ]

        return RoomCleanAirResult(
            room_volume_m3=volume,
            room_area_m2=area,
            recommended_ach=recommended_ach,
            required_cadr_m3h=required_cadr,
            existing_cadr_m3h=existing_cadr,
            achieved_ach=achieved_ach,
            adequacy_status=adequacy,
            time_to_clear_80pct_minutes=time_to_80,
            assumptions=assumptions,
            safety_guidelines=safety_guidelines,
        )

    @staticmethod
    def build_ventilation_timeline(
        forecast_records: list[HourlyForecastRecord],
        current_aqi: int | None = None,
    ) -> list[VentilationSlot]:
        """Generate 24-hour adaptive ventilation timeline combining atmospheric inversion science and pollutant forecast.

        Uses actual available pollutant forecast trends and full timestamps as slot identities.
        When inversion-specific meteorological parameters (sounding data, boundary layer height)
        are unmeasured, explicitly identifies the schedule as a general diurnal heuristic.
        """
        slots: list[VentilationSlot] = []

        if forecast_records:
            # Iterate through actual forecast timeline in order (starting at actual forecast start)
            target_records = forecast_records[:24]
        else:
            # Fallback: 24 synthetic hourly slots for 24-hour diurnal heuristic cycle
            target_records = []
            for h in range(24):
                target_records.append(
                    HourlyForecastRecord(
                        time=f"{h:02d}:00",
                        pm2_5=None,
                        pm10=None,
                        estimated_aqi=None,
                        notes="Diurnal heuristic schedule (no hourly forecast available)",
                    )
                )

        for rec in target_records:
            t_str = rec.time
            # Parse hour and full timestamp
            if "T" in t_str:
                _, time_part = t_str.split("T")
                hour = int(time_part.split(":")[0])
                slot_timestamp: str | None = t_str
            elif ":" in t_str:
                hour = int(t_str.split(":")[0])
                slot_timestamp = t_str
            else:
                hour = 0
                slot_timestamp = t_str

            period_str = "AM" if hour < 12 else "PM"
            display_hour = hour if 1 <= hour <= 12 else (hour - 12 if hour > 12 else 12)
            time_label = f"{display_hour:02d}:00 {period_str}"

            pm25 = rec.pm2_5

            # Adapt based on actual forecast PM2.5 if available
            is_extreme_pm25 = pm25 is not None and pm25 >= 200.0
            is_high_pm25 = pm25 is not None and pm25 >= 120.0
            has_forecast = pm25 is not None

            if 6 <= hour <= 9:
                inversion = "High (General Heuristic)"
                recommendation = "Seal Doors & Windows; Run HEPA"
                color = "#ff4d4d"
                rationale = (
                    "General diurnal heuristic: Nocturnal ground radiation cooling typically suppresses surface mixing layer. "
                    "Morning calm winds prevent dispersion. Restrict outdoor exercise."
                )
            elif 12 <= hour <= 15:
                if is_extreme_pm25:
                    inversion = "Low (General Heuristic)"
                    recommendation = "Keep Windows Closed (Severe Ambient Particulates)"
                    color = "#ff7e00"
                    rationale = (
                        f"Midday solar convection improves boundary mixing, but forecast PM2.5 is severe (~{pm25:.0f} µg/m³). "
                        "Avoid outdoor air intake until ambient levels subside."
                    )
                elif is_high_pm25:
                    inversion = "Low (General Heuristic)"
                    recommendation = "Brief Cross-Ventilation (10-15 min only)"
                    color = "#ffc000"
                    rationale = (
                        f"Midday thermal convective mixing elevated; forecast PM2.5 is ~{pm25:.0f} µg/m³. "
                        "Limit cross-ventilation to a short window to exchange CO2 without excessive particulate intake."
                    )
                elif not has_forecast:
                    # Missing forecast: do not manufacture falsely optimal recommendation
                    inversion = "Low (General Heuristic)"
                    recommendation = "Cautious / Brief Ventilation Window"
                    color = "#00e5b3"
                    rationale = (
                        "Midday solar radiation typically elevates atmospheric boundary layer. "
                        "Hourly forecast data unavailable; verify local conditions before opening windows."
                    )
                else:
                    inversion = "Low (General Heuristic)"
                    recommendation = "Optimal Cross-Ventilation (15-20 min)"
                    color = "#00e5b3"
                    rationale = (
                        "Midday solar radiation typically elevates atmospheric boundary layer. "
                        "Best available daily window for brief indoor carbon dioxide venting."
                    )
            elif 18 <= hour <= 21:
                inversion = "High (General Heuristic)"
                recommendation = "Seal Windows; Avoid Combustion"
                color = "#ff7e00"
                rationale = (
                    "General diurnal heuristic: Surface cooling coincides with evening traffic emissions. "
                    "Keep windows sealed."
                )
            else:
                inversion = "Moderate (General Heuristic)"
                recommendation = "Maintain Sealed Enclosure"
                color = "#ffc000"
                rationale = "Stable night-time boundary layer. Run bedroom HEPA filtration continuously for sleep protection."

            slots.append(
                VentilationSlot(
                    time_label=time_label,
                    hour_24=hour,
                    recommendation=recommendation,
                    status_color=color,
                    rationale=rationale,
                    pm25_estimate=pm25,
                    thermal_inversion_risk=inversion,
                    slot_timestamp=slot_timestamp,
                )
            )

        return slots

    @staticmethod
    def get_practical_indoor_hacks() -> list[dict[str, str]]:
        """Return curated, evidence-based indoor air quality hacks with defensible scientific rationale."""
        return [
            {
                "title": "Wet Mopping Over Dry Sweeping",
                "category": "Dust Control",
                "impact": "Eliminates resuspension of settled coarse and fine particles into breathing zones.",
                "action": "Use a microfiber damp mop daily instead of traditional broom sweeping, which re-aerosolizes settled toxic particulates.",
                "source": "WHO Indoor Air Quality Guidelines & EPA Particulate Matter Guidelines",
            },
            {
                "title": "Exhaust Hood Venting During Cooking",
                "category": "Combustion Mitigation",
                "impact": "Substantially reduces indoor particulate accumulation from high-heat frying and gas combustion.",
                "action": "Always run kitchen exhaust fan with the kitchen door closed to the rest of the home. Never ignite agarbatti (incense) or mosquito coils indoors during smog episodes.",
                "source": "ICMR Household Air Pollution Advisory & CPCB Guidelines",
            },
            {
                "title": "Window & Door Draught Sealing",
                "category": "Infiltration Barrier",
                "impact": "Decreases uncontrolled outdoor particulate infiltration through perimeter architectural gaps.",
                "action": "Apply self-adhesive foam weather-stripping tape along window frame gaps and use door sweep draft stoppers on exterior doors.",
                "source": "ASHRAE Standard 62.2 / LBNL Building Infiltration Guidance",
            },
            {
                "title": "Bedroom Clean Air Haven Strategy",
                "category": "Sleep Protection",
                "impact": "Ensures continuous low-PM2.5 exposure during vital 7-8 hour restorative sleep cycles.",
                "action": "Prioritize your air purifier capacity in the primary bedroom. Keep the bedroom door closed and run the purifier on quiet/medium speed continuously throughout the night.",
                "source": "Ministry of Health & Family Welfare (MoHFW) Advisory",
            },
        ]
