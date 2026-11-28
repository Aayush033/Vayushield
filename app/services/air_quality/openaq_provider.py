"""OpenAQ API v3 Air Quality Provider Adapter.

Strict adherence to OpenAQ API v3 specifications:
- Enforces OpenAQ maximum query radius of 25,000 metres (25 km).
- Requires valid X-API-Key; honest refusal if key is unconfigured.
- Extracts declared sensor parameter units from parameter definition.
- Parses actual physical sensor measurement timestamp and computes true data age.
- Never fabricates observation timestamps with datetime.now().
- Evaluates station proximity via Haversine distance rather than arbitrary first-result order.
- Rejects stale and malformed telemetry per explicit configurable policy.
- Restricts results to authenticated Indian monitoring stations.
"""

import math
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

logger = get_logger("air_quality.openaq_provider")

OPENAQ_V3_URL = "https://api.openaq.org/v3/locations"
MAX_OPENAQ_RADIUS_METERS = 25000  # Strict OpenAQ API v3 maximum limit
DEFAULT_MAX_STALE_HOURS = 48.0  # Reject sensors with no data within 48 hours


def convert_openaq_unit(
    pollutant: str, val: float, unit_str: str | None
) -> tuple[float, str] | None:
    """Convert and validate OpenAQ declared unit to Indian NAQI standard unit.

    Rejects missing, empty, or unknown units rather than silently assuming µg/m³.
    """
    if not unit_str or not isinstance(unit_str, str):
        return None

    u = unit_str.strip().lower()
    if pollutant == "CO":
        if u in ("mg/m³", "mg/m3", "mg/m^3"):
            return round(val, 2), "mg/m³"
        elif u in ("ppm", "parts per million"):
            # 1 ppm CO = 1.145 mg/m³ at 25°C, 1 atm
            return round(val * 1.145, 2), "mg/m³"
        elif u in ("µg/m³", "ug/m3", "µg/m3", "ug/m^3"):
            return round(val / 1000.0, 2), "mg/m³"
        return None
    else:
        if u in ("µg/m³", "ug/m3", "µg/m3", "ug/m^3", "micrograms/m3"):
            return round(val, 2), "µg/m³"
        elif u in ("ppm", "parts per million"):
            factors = {"NO2": 1880.0, "SO2": 2620.0, "O3": 1960.0, "NH3": 696.0}
            factor = factors.get(pollutant)
            if factor:
                return round(val * factor, 2), "µg/m³"
            return None
        elif u in ("ppb", "parts per billion"):
            factors = {"NO2": 1.88, "SO2": 2.62, "O3": 1.96, "NH3": 0.696}
            factor = factors.get(pollutant)
            if factor:
                return round(val * factor, 2), "µg/m³"
            return None
        return None


def haversine_distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance between two geographic coordinates in meters."""
    r = 6371000.0  # Earth radius in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return r * c


def parse_openaq_timestamp(datetime_val: Any) -> datetime | None:
    """Parse various timestamp representations returned by OpenAQ API v3."""
    if not datetime_val:
        return None

    iso_str: str | None = None
    if isinstance(datetime_val, str):
        iso_str = datetime_val
    elif isinstance(datetime_val, dict):
        iso_str = datetime_val.get("utc") or datetime_val.get("local")

    if not iso_str:
        return None

    try:
        # Standard ISO format parsing
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
    except (ValueError, TypeError):
        return None


class OpenAQProvider:
    """Fetches real ground monitoring station sensor data via OpenAQ API v3."""

    def __init__(
        self,
        api_key: str = "",
        timeout_seconds: float = 8.0,
        max_stale_hours: float = DEFAULT_MAX_STALE_HOURS,
    ) -> None:
        self.api_key = api_key.strip()
        self.timeout_seconds = timeout_seconds
        self.max_stale_hours = max_stale_hours

    @property
    def is_configured(self) -> bool:
        """Return True only if an authenticated API key is available."""
        return bool(self.api_key)

    @staticmethod
    def _filter_indian_candidates(
        results: list[dict[str, Any]],
        latitude: float,
        longitude: float,
        effective_radius: int,
    ) -> list[tuple[float, dict[str, Any]]]:
        """Validate country code and distance, returning sorted list of (distance_m, location)."""
        valid_candidates: list[tuple[float, dict[str, Any]]] = []

        for loc in results:
            country_info = loc.get("country")
            if not country_info:
                continue

            country_code = (
                country_info.get("code") if isinstance(country_info, dict) else country_info
            )
            if not country_code or not isinstance(country_code, str):
                continue

            norm_country = country_code.strip().upper()
            if norm_country != "IN":
                continue

            coords = loc.get("coordinates", {})
            if not isinstance(coords, dict):
                continue
            loc_lat = coords.get("latitude")
            loc_lon = coords.get("longitude")
            if loc_lat is None or loc_lon is None:
                continue

            try:
                c_lat_f = float(loc_lat)
                c_lon_f = float(loc_lon)
            except (ValueError, TypeError):
                continue

            dist = haversine_distance_meters(latitude, longitude, c_lat_f, c_lon_f)
            if dist <= effective_radius:
                valid_candidates.append((dist, loc))

        valid_candidates.sort(key=lambda item: item[0])
        return valid_candidates

    def _extract_sensor_pollutant(
        self, s: dict[str, Any], now_utc: datetime, station_name: str
    ) -> tuple[str, float, str, datetime] | None:
        """Parse, validate units, and check timestamp for an individual OpenAQ sensor."""
        param_obj = s.get("parameter", {})
        param_name = param_obj.get("name", "").upper()
        declared_unit = param_obj.get("units")

        mapped_name = None
        if "PM25" in param_name or "PM2.5" in param_name:
            mapped_name = "PM2.5"
        elif "PM10" in param_name:
            mapped_name = "PM10"
        elif "NO2" in param_name:
            mapped_name = "NO2"
        elif "SO2" in param_name:
            mapped_name = "SO2"
        elif "CO" in param_name:
            mapped_name = "CO"
        elif "O3" in param_name or "OZONE" in param_name:
            mapped_name = "O3"
        elif "NH3" in param_name:
            mapped_name = "NH3"
        elif "PB" in param_name or "LEAD" in param_name:
            mapped_name = "PB"

        if not mapped_name:
            return None

        latest = s.get("latest", {})
        if not latest or latest.get("value") is None:
            return None

        try:
            val = float(latest["value"])
        except (ValueError, TypeError):
            return None

        if val < 0.0 or math.isnan(val) or math.isinf(val):
            return None

        raw_unit = latest.get("unit") or declared_unit
        converted = convert_openaq_unit(mapped_name, val, raw_unit)
        if not converted:
            return None

        std_val, std_unit = converted
        reading_dt = parse_openaq_timestamp(latest.get("datetime"))
        if not reading_dt:
            return None

        from datetime import timedelta

        if reading_dt > now_utc + timedelta(minutes=15):
            return None

        age_hours = (now_utc - reading_dt).total_seconds() / 3600.0
        if age_hours > self.max_stale_hours:
            return None

        return (mapped_name, std_val, std_unit, reading_dt)

    @staticmethod
    def _assemble_compatible_readings(
        candidate_readings: list[tuple[str, float, str, datetime]],
    ) -> tuple[list[PollutantReading], datetime] | None:
        """Filter out incompatible older timestamps and build PollutantReading list."""
        if not candidate_readings:
            return None

        station_latest_ts = max(r[3] for r in candidate_readings)
        pollutants: list[PollutantReading] = []
        sensor_timestamps: list[datetime] = []
        seen_pollutants: set[str] = set()

        for m_name, s_val, s_unit, r_dt in candidate_readings:
            if (station_latest_ts - r_dt).total_seconds() > 7200.0:
                continue
            if m_name in seen_pollutants:
                continue

            seen_pollutants.add(m_name)
            sensor_timestamps.append(r_dt)
            pollutants.append(PollutantReading(name=m_name, value=s_val, unit=s_unit))

        if not pollutants or not sensor_timestamps:
            return None

        return pollutants, max(sensor_timestamps)

    def _build_station_record(
        self,
        city: str,
        loc: dict[str, Any],
        station_name: str,
        latitude: float,
        longitude: float,
        pollutants: list[PollutantReading],
        actual_observed_at: datetime,
        now_utc: datetime,
    ) -> AirQualityRecord | None:
        """Calculate detailed NAQI and construct AirQualityRecord for OpenAQ station."""
        raw_age_min = (now_utc - actual_observed_at).total_seconds() / 60.0
        if raw_age_min < -15.0:
            return None

        data_age_min = max(0.0, raw_age_min)
        is_fresh = raw_age_min >= -15.0 and data_age_min <= 180.0

        naqi_res = compute_detailed_naqi(
            pollutants=pollutants,
            is_24h_averaged=False,
            hours_available=1.0,
        )

        coords = loc.get("coordinates", {})
        station_lat = coords.get("latitude", latitude)
        station_lon = coords.get("longitude", longitude)
        loc_id = loc.get("id")

        return AirQualityRecord(
            city=city,
            station_name=station_name,
            latitude=station_lat,
            longitude=station_lon,
            aqi=naqi_res.aqi,
            dominant_pollutant=naqi_res.dominant_pollutant,
            category=naqi_res.category,
            category_color=naqi_res.category_color,
            health_advisory=naqi_res.health_advisory,
            pollutants=pollutants,
            observed_at=actual_observed_at,
            retrieved_at=now_utc,
            is_fresh=is_fresh,
            provider="OpenAQ v3",
            source_type=DataSourceType.MONITORING_STATION,
            source_url=f"https://openaq.org/locations/{loc_id}",
            data_quality_status="ground_sensor_telemetry",
            is_official_cpcb_naqi=False,
            naqi_status=naqi_res.naqi_status,
            data_age_minutes=round(data_age_min, 1),
            missing_required_pollutants=naqi_res.missing_required_pollutants,
        )

    async def fetch_latest_by_coords(
        self,
        city: str,
        latitude: float,
        longitude: float,
        radius_meters: int = MAX_OPENAQ_RADIUS_METERS,
    ) -> AirQualityRecord | None:
        """Fetch nearest active sensor readings from OpenAQ v3 with strict validation."""
        if not self.is_configured:
            logger.info("OpenAQ API key not configured; skipping OpenAQ provider request.")
            return None

        effective_radius = min(radius_meters, MAX_OPENAQ_RADIUS_METERS)
        if effective_radius <= 0:
            logger.warning("Invalid radius specified for OpenAQ query.")
            return None

        headers = {"Accept": "application/json", "X-API-Key": self.api_key}
        params: dict[str, str | int] = {
            "coordinates": f"{round(latitude, 4)},{round(longitude, 4)}",
            "radius": effective_radius,
            "limit": 10,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.get(OPENAQ_V3_URL, params=params, headers=headers)
                if resp.status_code != 200:
                    logger.warning(
                        f"OpenAQ API returned HTTP {resp.status_code} for {city}: {resp.text[:150]}"
                    )
                    return None

                data = resp.json()
                results = data.get("results", [])
                if not results:
                    return None

                valid_candidates = self._filter_indian_candidates(
                    results, latitude, longitude, effective_radius
                )
                if not valid_candidates:
                    return None

                now_utc = datetime.now(UTC)

                for _dist_m, loc in valid_candidates:
                    station_name = loc.get("name") or f"{city} OpenAQ Station"
                    sensors = loc.get("sensors", [])

                    candidate_readings: list[tuple[str, float, str, datetime]] = []
                    for s in sensors:
                        reading = self._extract_sensor_pollutant(s, now_utc, station_name)
                        if reading:
                            candidate_readings.append(reading)

                    assembled = self._assemble_compatible_readings(candidate_readings)
                    if not assembled:
                        continue

                    pollutants, actual_observed_at = assembled
                    rec = self._build_station_record(
                        city,
                        loc,
                        station_name,
                        latitude,
                        longitude,
                        pollutants,
                        actual_observed_at,
                        now_utc,
                    )
                    if rec:
                        return rec

                return None

        except httpx.RequestError as exc:
            logger.warning(f"OpenAQ HTTP connection error: {exc}")
            return None
