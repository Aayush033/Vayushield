"""Air Quality API Endpoints."""

from fastapi import APIRouter, HTTPException, Query

from app.core.exceptions import ResourceNotFoundError
from app.schemas.air_quality import (
    AirQualityRecord,
    HourlyForecastRecord,
    LocationLookupResponse,
)
from app.services.air_quality.manager import AirQualityService

router = APIRouter(prefix="/air-quality", tags=["Air Quality"])
aq_service = AirQualityService()


@router.get("/cities", response_model=list[LocationLookupResponse])
def search_cities(
    q: str = Query("", description="City search query string"),
) -> list[LocationLookupResponse]:
    """Search registered Indian cities and monitoring stations."""
    return aq_service.search_cities(q)


@router.get("/current", response_model=AirQualityRecord)
async def get_current_air_quality(
    city: str = Query("Delhi", description="Target city name"),
    latitude: float | None = Query(None, description="Optional GPS latitude"),
    longitude: float | None = Query(None, description="Optional GPS longitude"),
) -> AirQualityRecord:
    """Retrieve real-world air quality data with explicit source attribution."""
    try:
        return await aq_service.get_air_quality(
            city_name=city, latitude=latitude, longitude=longitude
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch air quality: {exc}") from exc


@router.get("/forecast", response_model=list[HourlyForecastRecord])
async def get_hourly_forecast(
    latitude: float = Query(28.6139, description="Location latitude"),
    longitude: float = Query(77.2090, description="Location longitude"),
) -> list[HourlyForecastRecord]:
    """Retrieve 24-hour hourly pollutant forecast from Open-Meteo atmospheric transport models."""
    try:
        return await aq_service.get_hourly_forecast(latitude, longitude)
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Failed to retrieve atmospheric forecast: {exc}"
        ) from exc
