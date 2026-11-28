"""API router registration."""

from fastapi import APIRouter

from app.api.air_quality import router as air_quality_router
from app.api.assistant import router as assistant_router
from app.api.community import router as community_router
from app.api.household import router as household_router
from app.api.impact import router as impact_router

api_router = APIRouter(prefix="/api")
api_router.include_router(air_quality_router)
api_router.include_router(household_router)
api_router.include_router(impact_router)
api_router.include_router(community_router)
api_router.include_router(assistant_router)

__all__ = ["api_router"]
