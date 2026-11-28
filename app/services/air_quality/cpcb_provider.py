"""CPCB & Open Government Data India (data.gov.in) Air Quality Provider Adapter.

Correct CPCB data handling rules:
- Strictly groups pollutant telemetry by discrete monitoring station and compatible observation time.
  Never combines records across different monitoring stations.
- Parses source timestamps from `last_update` metadata and calculates actual data age.
- Validates physical pollutant concentration ranges and units; rejects aberrant or negative values.
- Distinguishes official station measurements, cached observations, and partial estimates.
- Evaluates data completeness against official CPCB NAQI requirements (>=3 parameters, particulate required).
"""

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.logging import get_logger
from app.schemas.air_quality import (
    AirQualityRecord,
    DataSourceType,
    PollutantReading,
)
from app.services.air_quality.normalizer import compute_detailed_naqi

logger = get_logger("air_quality.cpcb_provider")

# Official data.gov.in Real-time Air Quality Index API resource
DATA_GOV_AQI_URL = "https://api.data.gov.in/resource/3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69"

# Reasonable physiological & atmospheric boundary thresholds for Indian urban monitoring
VALID_POLLUTANT_BOUNDS: dict[str, tuple[float, float, str]] = {
    "PM2.5": (0.0, 1000.0, "µg/m³"),
    "PM10": (0.0, 1500.0, "µg/m³"),
    "NO2": (0.0, 1000.0, "µg/m³"),
    "SO2": (0.0, 2000.0, "µg/m³"),
    "CO": (0.0, 100.0, "mg/m³"),
    "O3": (0.0, 1000.0, "µg/m³"),
    "NH3": (0.0, 2000.0, "µg/m³"),
    "PB": (0.0, 50.0, "µg/m³"),
}


def parse_cpcb_timestamp(ts_str: str | None) -> datetime | None:
    """Parse CPCB/data.gov.in last_update timestamp formats with strict timezone fidelity.

    Rules:
    - Preserves explicit UTC timestamps (ending in Z or explicit UTC offset).
    - Accurately interprets naive Indian Standard Time (IST) observations as UTC+5:30.
    - Never shifts already-explicit UTC timestamps.
    - Rejects missing, unparseable, or implausible future timestamps (>15 min into future).
    - Never manufactures current timestamps for missing observations.
    """
    if not ts_str or not isinstance(ts_str, str):
        return None

    cleaned = ts_str.strip()
    if not cleaned:
        return None

    now_utc = datetime.now(UTC)
    parsed: datetime | None = None

    # Check for explicit ISO format with Z or timezone offset
    if cleaned.endswith("Z") or ("+" in cleaned[10:] or "-" in cleaned[10:]):
        try:
            iso_clean = cleaned.replace("Z", "+00:00")
            dt = datetime.fromisoformat(iso_clean)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            parsed = dt.astimezone(UTC)
        except (ValueError, TypeError):
            pass

    if parsed is None:
        # Common CPCB native formats reported in Indian Standard Time (Asia/Kolkata, UTC+5:30)
        from datetime import timedelta, timezone

        ist_tz = timezone(timedelta(hours=5, minutes=30))
        formats = [
            "%d-%m-%Y %H:%M:%S",
            "%d/%m/%Y %H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S",
            "%d-%m-%Y %H:%M",
            "%Y-%m-%d %H:%M",
        ]
        for fmt in formats:
            try:
                dt = datetime.strptime(cleaned, fmt)
                dt_ist = dt.replace(tzinfo=ist_tz)
                parsed = dt_ist.astimezone(UTC)
                break
            except ValueError:
                continue

    if parsed is None:
        return None

    # Reject implausible future timestamps (allow max 15 min clock drift)
    from datetime import timedelta

    if parsed > now_utc + timedelta(minutes=15):
        logger.warning(f"Rejected implausible future timestamp: {parsed} (now: {now_utc})")
        return None

    return parsed


class CPCBProvider:
    """Fetches official Central Pollution Control Board (CPCB) data via Open Government Data India."""

    def __init__(self, api_key: str = "", timeout_seconds: float = 8.0) -> None:
        self.api_key = api_key.strip()
        self.timeout_seconds = timeout_seconds

    @property
    def is_configured(self) -> bool:
        """Return True only if an authenticated API key is available."""
        return bool(self.api_key)

    @staticmethod
    def _standardize_pollutant_name(p_id: str) -> str | None:
        """Map raw pollutant identifier string to standard pollutant symbol."""
        norm = p_id.upper().replace(".", "").strip()
        if "PM25" in norm or "PM2.5" in norm:
            return "PM2.5"
        if "PM10" in norm:
            return "PM10"
        if "NO2" in norm:
            return "NO2"
        if "SO2" in norm:
            return "SO2"
        if "CO" in norm:
            return "CO"
        if "O3" in norm or "OZONE" in norm:
            return "O3"
        if "NH3" in norm:
            return "NH3"
        if "PB" in norm or "LEAD" in norm:
            return "PB"
        return None

    @staticmethod
    def _validate_and_convert_unit(
        std_name: str, val_f: float, source_unit: str
    ) -> tuple[float, str, bool] | None:
        """Validate, convert, and normalize pollutant measurement units.

        Returns (converted_value, standard_unit, is_valid_for_official).
        Returns None if unit is physically incompatible or corrupt.
        """
        if not source_unit:
            # Missing units must never be assumed to be µg/m³ or mg/m³ for AQI computation.
            # Label accurately as unit unknown and exclude from regulatory calculations.
            return (val_f, "unknown", False)

        norm_unit = source_unit.replace("³", "3").replace("µ", "u").replace(" ", "").lower()

        if std_name == "CO":
            if norm_unit in ("mg/m3", "mg/m^3"):
                return (val_f, "mg/m³", True)
            if norm_unit in ("ppm",):
                # At 25°C, 1 atm, CO (MW 28.01): mg/m³ = ppm * (28.01 / 24.45) = 1.1456
                return (round(val_f * 1.1456, 2), "mg/m³", True)
            if norm_unit in ("ug/m3", "ug/m^3"):
                return (round(val_f / 1000.0, 3), "mg/m³", True)
            return None

        # Particulate matter and lead must strictly be mass concentration (µg/m³), never volume ratio (ppm/ppb)
        if std_name in ("PM2.5", "PM10", "PB"):
            if norm_unit in ("ug/m3", "ug/m^3"):
                return (val_f, "µg/m³", True)
            return None

        # Gaseous pollutants (NO2, SO2, O3, NH3) can be µg/m³ or converted from ppb/ppm
        if norm_unit in ("ug/m3", "ug/m^3"):
            return (val_f, "µg/m³", True)
        if norm_unit in ("ppb",):
            factors = {"NO2": 1.882, "SO2": 2.620, "O3": 1.963, "NH3": 0.697}
            conv = round(val_f * factors.get(std_name, 1.0), 2)
            return (conv, "µg/m³", True)
        if norm_unit in ("ppm",):
            factors = {"NO2": 1882.0, "SO2": 2620.0, "O3": 1963.0, "NH3": 697.0}
            conv = round(val_f * factors.get(std_name, 1000.0), 2)
            return (conv, "µg/m³", True)

        return None

    @staticmethod
    def _validate_averaging_period(std_name: str, dur_str: str) -> tuple[bool, int | None]:
        """Validate regulatory averaging period strictly by pollutant.

        CO and O3 strictly require 8-hour averaging. 24-hour CO/O3 is NOT accepted.
        PM2.5, PM10, NO2, SO2, NH3, PB strictly require 24-hour averaging.
        """
        import re

        dur_match = re.search(r"\b(\d+)\s*(?:hour|h|hr|hours|hrs)\b", dur_str.lower())
        parsed_dur = int(dur_match.group(1)) if dur_match else None

        if std_name in ("CO", "O3"):
            # Strictly 8-hour averaging for CO and Ozone! Reject 24h, 1h, 12h, 18h
            is_valid = (
                parsed_dur == 8
                or any(
                    term in dur_str.lower()
                    for term in ("8-hour", "8h", "8 hour", "8hrs", "8 hours", "moving 8")
                )
            ) and parsed_dur not in (1, 12, 18, 24)
            return is_valid, parsed_dur

        # Strictly 24-hour averaging for PM2.5, PM10, NO2, SO2, NH3, PB
        is_valid = (
            parsed_dur == 24
            or any(
                term in dur_str.lower()
                for term in (
                    "24-hour",
                    "24h",
                    "24 hour",
                    "24hrs",
                    "24 hours",
                    "daily",
                    "moving 24",
                )
            )
        ) and parsed_dur not in (1, 8, 12, 18)
        return is_valid, parsed_dur

    def _parse_time_records(
        self, time_records: list[dict[str, Any]], station_name: str
    ) -> tuple[list[PollutantReading], set[str], dict[str, float]]:
        """Parse, validate physical ranges, convert units, and check completeness for station readings."""
        pollutants: list[PollutantReading] = []
        seen_pollutants: set[str] = set()
        regulatory_compliant_pollutants: set[str] = set()
        pollutant_hours_map: dict[str, float] = {}

        for r in time_records:
            # Preserve numeric zero: explicit None and empty-string check
            avg_val = r.get("pollutant_avg")
            if avg_val is None or (isinstance(avg_val, str) and avg_val.strip() == ""):
                avg_val = r.get("avg_value")
            if avg_val is None or (isinstance(avg_val, str) and avg_val.strip() == ""):
                continue

            try:
                val_f = float(avg_val)
            except (ValueError, TypeError):
                continue

            p_id = str(r.get("pollutant_id", ""))
            std_name = self._standardize_pollutant_name(p_id)
            if not std_name or std_name in seen_pollutants:
                continue

            # 1. Parse source unit and convert value to normalized unit
            source_unit = str(r.get("unit") or r.get("pollutant_unit") or "").strip()
            unit_res = self._validate_and_convert_unit(std_name, val_f, source_unit)
            if unit_res is None:
                logger.warning(
                    f"Rejecting incompatible unit '{source_unit}' for {std_name} from station {station_name}"
                )
                continue

            converted_val, standard_unit, is_unit_official = unit_res

            # 2. Validate converted value against corresponding physical sensor bounds
            bounds = VALID_POLLUTANT_BOUNDS.get(std_name)
            if bounds:
                min_val, max_val, _ = bounds
                if converted_val < min_val or converted_val > max_val:
                    logger.warning(
                        f"Rejecting abnormal {std_name} reading ({converted_val} {standard_unit}) from station {station_name}"
                    )
                    continue
            else:
                if converted_val < 0.0:
                    continue

            # Validate regulatory averaging duration
            dur_str = str(r.get("averaging_period") or r.get("duration") or "")
            has_valid_period, _ = self._validate_averaging_period(std_name, dur_str)

            # Completeness: Never assume 24 hours if coverage metadata is missing!
            hrs_avail: float | None = None
            if r.get("hours_available") is not None:
                try:
                    hrs_avail = float(r["hours_available"])
                except (ValueError, TypeError):
                    pass
            elif r.get("duration_hours") is not None:
                try:
                    hrs_avail = float(r["duration_hours"])
                except (ValueError, TypeError):
                    pass

            has_completeness = hrs_avail is not None and hrs_avail >= 16.0
            pollutant_hours_map[std_name] = hrs_avail if hrs_avail is not None else 0.0

            if has_valid_period and has_completeness and is_unit_official:
                regulatory_compliant_pollutants.add(std_name)

            seen_pollutants.add(std_name)
            pollutants.append(
                PollutantReading(
                    name=std_name,
                    value=round(converted_val, 2),
                    unit=standard_unit,
                    averaging_hours=hrs_avail,
                )
            )

        return pollutants, regulatory_compliant_pollutants, pollutant_hours_map

    def _score_and_build_station_record(
        self,
        city: str,
        station_name: str,
        latitude: float,
        longitude: float,
        pollutants: list[PollutantReading],
        regulatory_compliant_pollutants: set[str],
        pollutant_hours_map: dict[str, float],
        obs_dt: datetime,
        now_utc: datetime,
        is_fresh: bool,
    ) -> tuple[int, AirQualityRecord]:
        """Compute NAQI result and score candidate station for best representative selection."""
        has_compliant_pm = (
            "PM2.5" in regulatory_compliant_pollutants or "PM10" in regulatory_compliant_pollutants
        )
        is_regulatory_cpcb = (
            len(regulatory_compliant_pollutants) >= 3 and has_compliant_pm and is_fresh
        )

        if is_regulatory_cpcb:
            hours_available = min(
                (
                    pollutant_hours_map[name]
                    for name in regulatory_compliant_pollutants
                    if pollutant_hours_map.get(name, 0.0) > 0
                ),
                default=24.0,
            )
            is_24h = True
            calc_pollutants = [
                p
                for p in pollutants
                if p.name in regulatory_compliant_pollutants and p.unit != "unknown"
            ]
        else:
            hours_available = 12.0
            is_24h = False
            # Unknown-unit measurements must never influence indicative AQI
            calc_pollutants = [p for p in pollutants if p.unit != "unknown"]

        naqi_res = compute_detailed_naqi(
            pollutants=calc_pollutants,
            is_24h_averaged=is_24h,
            hours_available=hours_available,
        )

        score = len(pollutants) * 10
        if any(p.name in ("PM2.5", "PM10") for p in pollutants):
            score += 20
        if is_fresh:
            score += 15

        data_age = max(0.0, (now_utc - obs_dt).total_seconds() / 60.0)

        record = AirQualityRecord(
            city=city,
            station_name=station_name,
            latitude=latitude,
            longitude=longitude,
            aqi=naqi_res.aqi,
            dominant_pollutant=naqi_res.dominant_pollutant,
            category=naqi_res.category,
            category_color=naqi_res.category_color,
            health_advisory=naqi_res.health_advisory,
            pollutants=pollutants,
            observed_at=obs_dt,
            retrieved_at=now_utc,
            is_fresh=is_fresh,
            provider="CPCB / Open Government Data India",
            source_type=DataSourceType.OFFICIAL_CPCB if is_fresh else DataSourceType.CACHED,
            source_url="https://www.data.gov.in/catalog/real-time-air-quality-index",
            data_quality_status="official_cpcb_station" if is_fresh else "stale_cpcb_reading",
            is_official_cpcb_naqi=naqi_res.is_official_cpcb_naqi if is_fresh else False,
            naqi_status=naqi_res.naqi_status if is_fresh else "stale_station_reading",
            data_age_minutes=round(data_age, 1),
            missing_required_pollutants=naqi_res.missing_required_pollutants,
        )
        return score, record

    async def fetch_city_aqi(
        self, city: str, latitude: float, longitude: float
    ) -> AirQualityRecord | None:
        """Fetch official CPCB monitoring station readings with per-station grouping and validation."""
        if not self.is_configured:
            logger.info("CPCB / data.gov.in API key not configured; skipping direct OGD query.")
            return None

        params: dict[str, str | int] = {
            "api-key": self.api_key,
            "format": "json",
            "filters[city]": city.capitalize(),
            "limit": 50,  # Fetch sufficient records to allow station-level grouping
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.get(DATA_GOV_AQI_URL, params=params)
                if resp.status_code != 200:
                    logger.warning(
                        f"data.gov.in returned HTTP {resp.status_code}: {resp.text[:150]}"
                    )
                    return None

                data = resp.json()
                records = data.get("records", [])
                if not records:
                    logger.info(f"data.gov.in returned 0 records for city: {city}")
                    return None

                # 1. GROUP BY STATION NAME to ensure records from different stations are NEVER combined
                stations_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
                for r in records:
                    st_name = r.get("station") or r.get("station_name")
                    if st_name:
                        stations_map[st_name.strip()].append(r)

                if not stations_map:
                    return None

                now_utc = datetime.now(UTC)
                best_station_record: AirQualityRecord | None = None
                best_station_score = -1

                for station_name, st_records in stations_map.items():
                    # 2. Group by observation time within station
                    by_time: dict[str, list[dict[str, Any]]] = defaultdict(list)
                    for r in st_records:
                        ts_raw = str(r.get("last_update") or r.get("created_date") or "").strip()
                        by_time[ts_raw].append(r)

                    # Select the latest compatible timestamp bucket for this station
                    for time_str, time_records in by_time.items():
                        obs_dt = parse_cpcb_timestamp(time_str)
                        if not obs_dt:
                            logger.warning(
                                f"Unparseable CPCB source timestamp '{time_str}' from station '{station_name}'; skipping unverified observation."
                            )
                            continue

                        # Freshness calculation from actual observation timestamp
                        data_age_min = (now_utc - obs_dt).total_seconds() / 60.0
                        is_fresh = data_age_min <= 360.0  # Fresh if within 6 hours

                        pollutants, compliant_pollutants, hours_map = self._parse_time_records(
                            time_records, station_name
                        )
                        if not pollutants:
                            continue

                        score, record = self._score_and_build_station_record(
                            city,
                            station_name,
                            latitude,
                            longitude,
                            pollutants,
                            compliant_pollutants,
                            hours_map,
                            obs_dt,
                            now_utc,
                            is_fresh,
                        )
                        if score > best_station_score:
                            best_station_score = score
                            best_station_record = record

                return best_station_record

        except httpx.RequestError as exc:
            logger.warning(f"data.gov.in request failed: {exc}")
            return None
