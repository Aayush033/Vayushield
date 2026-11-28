"""VayuShield AI Unified Air Quality Management Service."""

import time
from datetime import UTC, datetime

from app.config import get_settings
from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.schemas.air_quality import (
    AirQualityRecord,
    DataSourceType,
    HourlyForecastRecord,
    LocationLookupResponse,
    PollutantReading,
)
from app.services.air_quality.cpcb_provider import CPCBProvider
from app.services.air_quality.forecast_provider import OpenMeteoForecastProvider
from app.services.air_quality.openaq_provider import OpenAQProvider
from app.services.air_quality.registry import INDIAN_CITIES, lookup_city_info

logger = get_logger("air_quality.manager")


class AirQualityService:
    """Orchestrates air quality data providers, caching, and source attribution."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.cpcb_provider = CPCBProvider(
            api_key=self.settings.cpcb_api_key,
            timeout_seconds=self.settings.request_timeout_seconds,
        )
        self.openaq_provider = OpenAQProvider(
            api_key=self.settings.openaq_api_key,
            timeout_seconds=self.settings.request_timeout_seconds,
        )
        self.forecast_provider = OpenMeteoForecastProvider(
            timeout_seconds=self.settings.request_timeout_seconds
        )
        # In-memory cache: city_key -> (timestamp, AirQualityRecord)
        self._record_cache: dict[str, tuple[float, AirQualityRecord]] = {}
        # Forecast cache: (lat, lon) -> (timestamp, list[HourlyForecastRecord])
        self._forecast_cache: dict[
            tuple[float, float], tuple[float, list[HourlyForecastRecord]]
        ] = {}

    def search_cities(self, query: str) -> list[LocationLookupResponse]:
        """Search Indian cities registry."""
        results: list[LocationLookupResponse] = []
        clean_q = query.lower().strip()

        for key, info in INDIAN_CITIES.items():
            if not clean_q or clean_q in key or clean_q in info["display_name"].lower():
                results.append(
                    LocationLookupResponse(
                        city=info["display_name"],
                        state=info["state"],
                        latitude=info["latitude"],
                        longitude=info["longitude"],
                        stations=info.get("stations", []),
                    )
                )

        return results

    async def get_air_quality(
        self,
        city_name: str = "Delhi",
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> AirQualityRecord:
        """Retrieve real air quality data with tiered provider fallback and explicit source tagging."""
        city_key = city_name.lower().strip()
        matched = lookup_city_info(city_key)

        lat = latitude
        lon = longitude
        display_name = city_name

        if matched:
            _, city_info = matched
            lat = lat or city_info["latitude"]
            lon = lon or city_info["longitude"]
            display_name = city_info["display_name"]
        elif lat is None or lon is None:
            # Honest unsupported-location response; NEVER silently substitute Delhi
            raise ResourceNotFoundError(
                "Air quality observation",
                f"City '{city_name}' is not in the registered monitoring database. "
                "Please select a supported Indian city or provide explicit latitude and longitude coordinates.",
            )

        cache_key = f"{round(lat, 3)}_{round(lon, 3)}"
        now_ts = time.time()

        # Check Cache
        if cache_key in self._record_cache:
            ts, cached_rec = self._record_cache[cache_key]
            age = now_ts - ts
            if age < self.settings.cache_ttl_seconds:
                now_utc = datetime.now(UTC)
                # Compute actual data age strictly from original observation timestamp
                if cached_rec.observed_at:
                    obs_age_min = max(
                        0.0, (now_utc - cached_rec.observed_at).total_seconds() / 60.0
                    )
                else:
                    obs_age_min = cached_rec.data_age_minutes or (age / 60.0)

                # Honest freshness preservation: A stale source observation MUST remain stale.
                # Cache insertion time never resets source observation age or converts stale data into fresh data.
                source_is_fresh = bool(cached_rec.is_fresh and obs_age_min <= 180.0)

                return cached_rec.model_copy(
                    update={
                        "is_fresh": source_is_fresh,
                        "data_age_minutes": round(obs_age_min, 1),
                        "observation_age_minutes": round(obs_age_min, 1),
                        "retrieved_at": now_utc,
                    }
                )

        # 1. Try CPCB / data.gov.in (if API key configured)
        cpcb_record = await self.cpcb_provider.fetch_city_aqi(display_name, lat, lon)
        if cpcb_record:
            self._record_cache[cache_key] = (now_ts, cpcb_record)
            return cpcb_record

        # 2. Try OpenAQ API v3 ground sensor stations
        openaq_record = await self.openaq_provider.fetch_latest_by_coords(display_name, lat, lon)
        if openaq_record:
            self._record_cache[cache_key] = (now_ts, openaq_record)
            return openaq_record

        # 3. Use Open-Meteo hourly current atmospheric model analysis
        # Clearly distinguished as MODEL_FORECAST
        try:
            forecasts = await self.forecast_provider.fetch_hourly_forecast(lat, lon)
            if forecasts:
                current_hour = forecasts[0]
                pollutants: list[PollutantReading] = []
                if current_hour.pm2_5 is not None:
                    pollutants.append(
                        PollutantReading(name="PM2.5", value=current_hour.pm2_5, unit="µg/m³")
                    )
                if current_hour.pm10 is not None:
                    pollutants.append(
                        PollutantReading(name="PM10", value=current_hour.pm10, unit="µg/m³")
                    )
                if current_hour.no2 is not None:
                    pollutants.append(
                        PollutantReading(name="NO2", value=current_hour.no2, unit="µg/m³")
                    )
                if current_hour.so2 is not None:
                    pollutants.append(
                        PollutantReading(name="SO2", value=current_hour.so2, unit="µg/m³")
                    )
                if current_hour.co is not None:
                    pollutants.append(
                        PollutantReading(name="CO", value=current_hour.co, unit="mg/m³")
                    )
                if current_hour.ozone is not None:
                    pollutants.append(
                        PollutantReading(name="O3", value=current_hour.ozone, unit="µg/m³")
                    )

                # Parse actual model forecast timestamp (in Asia/Kolkata or explicit UTC)
                from datetime import timedelta, timezone

                ist_tz = timezone(timedelta(hours=5, minutes=30))
                try:
                    iso_clean = current_hour.time.replace("Z", "+00:00")
                    dt_parsed = datetime.fromisoformat(iso_clean)
                    if dt_parsed.tzinfo is None:
                        dt_local = dt_parsed.replace(tzinfo=ist_tz)
                    else:
                        dt_local = dt_parsed
                    actual_forecast_dt = dt_local.astimezone(UTC)
                except Exception:
                    logger.warning(
                        f"Rejecting malformed model forecast timestamp '{current_hour.time}' for {display_name}"
                    )
                    actual_forecast_dt = None

                if not actual_forecast_dt:
                    # Never turn invalid timestamp data into datetime.now()!
                    raise ValueError(f"Malformed forecast timestamp for {display_name}")

                now_utc = datetime.now(UTC)
                time_diff_sec = (now_utc - actual_forecast_dt).total_seconds()
                time_diff_min = time_diff_sec / 60.0

                # Strict separation of future forecast from past/current observations:
                # Never classify a future forecast as a fresh current observation merely because |diff| <= 120m!
                obs_age_val: float | None
                if time_diff_sec < -300:  # More than 5 minutes in future
                    is_fresh = False
                    obs_age_val = None
                    forecast_lead_min = max(0.0, round(-time_diff_min, 1))
                    data_age_min = 0.0
                else:
                    obs_age_val = max(0.0, round(time_diff_min, 1))
                    forecast_lead_min = 0.0
                    data_age_min = obs_age_val
                    # Fresh current analysis only if elapsed time between 0 and 120 minutes
                    is_fresh = 0.0 <= time_diff_min <= 120.0

                from app.services.air_quality.normalizer import compute_detailed_naqi

                naqi_res = compute_detailed_naqi(
                    pollutants=pollutants,
                    is_24h_averaged=False,
                    hours_available=1.0,
                )

                model_record = AirQualityRecord(
                    city=display_name,
                    station_name=f"{display_name} Regional Atmospheric Grid",
                    latitude=lat,
                    longitude=lon,
                    aqi=naqi_res.aqi,
                    dominant_pollutant=naqi_res.dominant_pollutant,
                    category=naqi_res.category,
                    category_color=naqi_res.category_color,
                    health_advisory=(
                        f"{naqi_res.health_advisory} [Model Projection: Atmospheric chemical transport "
                        f"model grid (CAMS/SILAM); indicative model estimate, not official ground CAAQMS observation.]"
                    ),
                    pollutants=pollutants,
                    observed_at=actual_forecast_dt,
                    retrieved_at=now_utc,
                    is_fresh=is_fresh,
                    provider="Open-Meteo Air Quality Model (CAMS/SILAM)",
                    source_type=DataSourceType.MODEL_FORECAST,
                    source_url="https://open-meteo.com/en/docs/air-quality-api",
                    data_quality_status="model_derived_current_analysis",
                    is_official_cpcb_naqi=False,
                    naqi_status="model_derived_indicator",
                    data_age_minutes=data_age_min,
                    observation_age_minutes=obs_age_val,
                    forecast_valid_time=actual_forecast_dt,
                    forecast_lead_minutes=forecast_lead_min,
                    missing_required_pollutants=naqi_res.missing_required_pollutants,
                )
                self._record_cache[cache_key] = (now_ts, model_record)
                return model_record
        except Exception as exc:
            logger.error(f"Error fetching model forecast for {display_name}: {exc}")

        # If previous cache exists, return stale with recalculated data age and provenance
        if cache_key in self._record_cache:
            _, stale_rec = self._record_cache[cache_key]
            now_utc = datetime.now(UTC)
            stale_age_min: float | None
            if stale_rec.observed_at:
                stale_age_min = max(0.0, (now_utc - stale_rec.observed_at).total_seconds() / 60.0)
            else:
                stale_age_min = stale_rec.data_age_minutes

            # Stale quality status: do not convert model forecast into ground observation
            if stale_rec.source_type == DataSourceType.MODEL_FORECAST:
                quality_status = "stale_cached_model_forecast"
            elif stale_rec.data_quality_status.startswith("stale"):
                quality_status = stale_rec.data_quality_status
            else:
                quality_status = f"stale_cached_{stale_rec.data_quality_status}"

            return stale_rec.model_copy(
                update={
                    "is_fresh": False,
                    "source_type": DataSourceType.CACHED,
                    "data_quality_status": quality_status,
                    "retrieved_at": now_utc,
                    "data_age_minutes": round(stale_age_min, 1)
                    if stale_age_min is not None
                    else None,
                    "observation_age_minutes": (
                        round(stale_age_min, 1) if stale_age_min is not None else None
                    ),
                }
            )

        # Honest failure state
        raise ResourceNotFoundError("Air quality observation", display_name)

    async def get_hourly_forecast(
        self, latitude: float, longitude: float
    ) -> list[HourlyForecastRecord]:
        """Fetch 24-hour forecast from Open-Meteo with cache validity and current-hour re-filtering."""
        from app.services.air_quality.forecast_provider import get_current_kolkata_iso_hour

        key = (round(latitude, 3), round(longitude, 3))
        now_ts = time.time()
        current_hour_iso = get_current_kolkata_iso_hour()

        if key in self._forecast_cache:
            ts, records = self._forecast_cache[key]
            if now_ts - ts < self.settings.cache_ttl_seconds:
                # Re-filter cached forecasts against current time before returning them
                filtered = [r for r in records if r.time >= current_hour_iso]
                if filtered:
                    return filtered

        records = await self.forecast_provider.fetch_hourly_forecast(latitude, longitude)
        self._forecast_cache[key] = (now_ts, records)
        return records
