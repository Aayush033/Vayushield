"""Open-Meteo Air Quality Forecast Provider Adapter.

Correct Forecast Handling Rules:
- Filters forecast series relative to current local time (Asia/Kolkata).
- Replaces midnight-anchored first 24 hours with the genuine current-to-future 24-hour horizon.
- Preserves actual source forecast timestamps for every hour.
- Strictly separates atmospheric chemical transport model projections from ground station observations.
- Never fabricates official CPCB NAQI labels for model forecast hours.
"""

from datetime import datetime, timedelta, timezone

import httpx

from app.core.exceptions import AirQualityProviderError
from app.core.logging import get_logger
from app.schemas.air_quality import DataSourceType, HourlyForecastRecord
from app.services.air_quality.normalizer import calculate_sub_index

logger = get_logger("air_quality.forecast_provider")

OPEN_METEO_AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
IST_TZ = timezone(timedelta(hours=5, minutes=30))


def get_current_kolkata_iso_hour() -> str:
    """Return the current hour in Asia/Kolkata as 'YYYY-MM-DDTHH:00'."""
    now_ist = datetime.now(IST_TZ)
    return now_ist.strftime("%Y-%m-%dT%H:00")


class OpenMeteoForecastProvider:
    """Fetches atmospheric chemical transport model pollutant forecasts from Open-Meteo."""

    def __init__(self, timeout_seconds: float = 8.0) -> None:
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _find_current_hour_index(times: list[str], current_hour_prefix: str) -> int | None:
        """Find the earliest forecast index matching or succeeding current Kolkata local hour."""
        for idx, t_str in enumerate(times):
            if t_str >= current_hour_prefix:
                return idx
        return None

    @staticmethod
    def _parse_single_hourly_record(
        i: int,
        times: list[str],
        pm25_vals: list[float | None],
        pm10_vals: list[float | None],
        no2_vals: list[float | None],
        so2_vals: list[float | None],
        co_vals: list[float | None],
        ozone_vals: list[float | None],
    ) -> HourlyForecastRecord | None:
        """Parse, validate, and compute sub-indices for a single hourly forecast slot."""
        t_str = times[i]
        # Validate timestamp structure (YYYY-MM-DDTHH:MM)
        try:
            datetime.fromisoformat(t_str)
        except (ValueError, TypeError):
            logger.warning(f"Rejecting malformed forecast timestamp: {t_str}")
            return None

        p25 = pm25_vals[i] if i < len(pm25_vals) else None
        p10 = pm10_vals[i] if i < len(pm10_vals) else None
        no2 = no2_vals[i] if i < len(no2_vals) else None
        so2 = so2_vals[i] if i < len(so2_vals) else None
        raw_co = co_vals[i] if i < len(co_vals) else None
        co_mg = round(raw_co / 1000.0, 2) if raw_co is not None else None
        o3 = ozone_vals[i] if i < len(ozone_vals) else None

        subs: list[float] = []
        if p25 is not None and p25 >= 0:
            s25 = calculate_sub_index("PM2.5", p25)
            if s25 is not None:
                subs.append(s25)
        if p10 is not None and p10 >= 0:
            s10 = calculate_sub_index("PM10", p10)
            if s10 is not None:
                subs.append(s10)

        est_indicator = int(round(max(subs))) if subs else None

        return HourlyForecastRecord(
            time=t_str,
            pm2_5=round(p25, 1) if p25 is not None else None,
            pm10=round(p10, 1) if p10 is not None else None,
            no2=round(no2, 1) if no2 is not None else None,
            so2=round(so2, 1) if so2 is not None else None,
            co=co_mg,
            ozone=round(o3, 1) if o3 is not None else None,
            estimated_aqi=est_indicator,
            source_type=DataSourceType.MODEL_FORECAST,
            notes="Atmospheric chemical transport model forecast (Open-Meteo CAMS/SILAM; indicative only, not official CPCB NAQI)",
        )

    async def fetch_hourly_forecast(
        self, latitude: float, longitude: float
    ) -> list[HourlyForecastRecord]:
        """Fetch 24-hour current-relative hourly pollutant forecast for given coordinates."""
        params: dict[str, str | int | float] = {
            "latitude": round(latitude, 4),
            "longitude": round(longitude, 4),
            "hourly": "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone",
            "timezone": "Asia/Kolkata",
            "forecast_days": 3,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.get(OPEN_METEO_AQ_URL, params=params)
                if response.status_code != 200:
                    logger.warning(
                        f"Open-Meteo returned status {response.status_code}: {response.text[:200]}"
                    )
                    raise AirQualityProviderError(
                        provider="Open-Meteo",
                        message=f"HTTP {response.status_code}",
                        status_code=response.status_code,
                    )

                data = response.json()
                if not isinstance(data, dict):
                    logger.warning("Rejecting malformed Open-Meteo forecast response (not a dict)")
                    return []

                hourly = data.get("hourly")
                if not isinstance(hourly, dict):
                    logger.warning("Rejecting malformed Open-Meteo forecast: missing hourly dict")
                    return []

                times: list[str] = hourly.get("time", [])
                if not times or not isinstance(times, list):
                    return []

                # Find the starting index matching current local time in Asia/Kolkata
                current_hour_prefix = get_current_kolkata_iso_hour()
                start_idx = self._find_current_hour_index(times, current_hour_prefix)

                if start_idx is None:
                    # If no forecast timestamp is at or after current time, return empty list instead of starting at index 0!
                    logger.warning(
                        f"No forecast entries at or after current hour {current_hour_prefix}; rejecting past-only data."
                    )
                    return []

                end_idx = min(start_idx + 24, len(times))
                pm25_vals = hourly.get("pm2_5", [])
                pm10_vals = hourly.get("pm10", [])
                no2_vals = hourly.get("nitrogen_dioxide", [])
                so2_vals = hourly.get("sulphur_dioxide", [])
                co_vals = hourly.get("carbon_monoxide", [])
                ozone_vals = hourly.get("ozone", [])

                records: list[HourlyForecastRecord] = []
                for i in range(start_idx, end_idx):
                    rec = self._parse_single_hourly_record(
                        i,
                        times,
                        pm25_vals,
                        pm10_vals,
                        no2_vals,
                        so2_vals,
                        co_vals,
                        ozone_vals,
                    )
                    if rec:
                        records.append(rec)

                return records

        except httpx.RequestError as exc:
            logger.error(f"Open-Meteo connection error: {exc}")
            raise AirQualityProviderError(
                provider="Open-Meteo",
                message=f"Network connection failed: {exc}",
            ) from exc
