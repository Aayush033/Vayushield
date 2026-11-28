"""VayuShield AI Air Quality Schemas."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class AQICategory(str, Enum):
    """Official CPCB National AQI Categories."""

    GOOD = "Good"
    SATISFACTORY = "Satisfactory"
    MODERATE = "Moderate"
    POOR = "Poor"
    VERY_POOR = "Very Poor"
    SEVERE = "Severe"
    UNKNOWN = "Unknown"


class PollutantReading(BaseModel):
    """Individual pollutant measurement."""

    name: str  # PM2.5, PM10, NO2, SO2, CO, O3, NH3, PB
    value: float
    unit: str  # µg/m³ or mg/m³
    sub_index: float | None = None
    category: AQICategory | None = None
    averaging_hours: float | None = None


class DataSourceType(str, Enum):
    """Classification of air quality data source."""

    OFFICIAL_CPCB = "official_cpcb"
    MONITORING_STATION = "monitoring_station"
    MODEL_FORECAST = "model_forecast"
    CACHED = "cached"
    UNAVAILABLE = "unavailable"


class AirQualityRecord(BaseModel):
    """Complete air quality observation report."""

    city: str
    station_name: str | None = None
    latitude: float
    longitude: float
    aqi: int | None = None
    dominant_pollutant: str | None = None
    category: AQICategory = AQICategory.UNKNOWN
    category_color: str = "#888888"
    health_advisory: str = ""
    pollutants: list[PollutantReading] = Field(default_factory=list)
    observed_at: datetime
    retrieved_at: datetime
    is_fresh: bool = True
    provider: str
    source_type: DataSourceType
    source_url: str
    data_quality_status: str = "verified"
    is_official_cpcb_naqi: bool = False
    naqi_status: str = "estimated_pollution_indicator"
    data_age_minutes: float | None = None
    observation_age_minutes: float | None = None
    forecast_valid_time: datetime | None = None
    forecast_lead_minutes: float | None = None
    missing_required_pollutants: list[str] = Field(default_factory=list)


class HourlyForecastRecord(BaseModel):
    """Hourly pollutant forecast from chemical transport models."""

    time: str
    pm2_5: float | None = None
    pm10: float | None = None
    no2: float | None = None
    so2: float | None = None
    co: float | None = None
    ozone: float | None = None
    estimated_aqi: int | None = None
    source_type: DataSourceType = DataSourceType.MODEL_FORECAST
    notes: str = "Open-Meteo atmospheric chemical transport model forecast (non-ground sensor)"


class LocationLookupResponse(BaseModel):
    """City and nearest station lookup result."""

    city: str
    state: str
    latitude: float
    longitude: float
    stations: list[str] = Field(default_factory=list)
