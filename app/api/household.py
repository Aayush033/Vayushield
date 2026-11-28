"""Household Air Protection API Endpoints."""

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.exceptions import ModelGenerationError
from app.core.security import is_valid_session_id
from app.db.database import get_db
from app.db.repositories import HouseholdRepository
from app.schemas.household import (
    HouseholdAirShieldResponse,
    HouseholdProfileSchema,
    RoomCleanAirResult,
)
from app.services.ai.gemini_client import GeminiFallbackService
from app.services.ai.prompts import SYSTEM_INSTRUCTION, build_household_routine_prompt
from app.services.air_quality.manager import AirQualityService
from app.services.household.recommendation_engine import HouseholdRecommendationEngine

router = APIRouter(prefix="/household", tags=["Household Air Protection"])
aq_service = AirQualityService()
engine = HouseholdRecommendationEngine()
ai_service = GeminiFallbackService()


def resolve_session_id(
    request: Request,
    x_session_id: str | None = Header(None, alias="X-Session-ID"),
) -> str | None:
    """Extract and validate session token strictly from secure cookie or X-Session-ID header.

    Query parameters are never trusted as proof of session identity.
    """
    sid = request.cookies.get("vayushield_session") or x_session_id
    if sid and is_valid_session_id(sid):
        return sid.strip()
    return None


@router.get("/profile", response_model=HouseholdProfileSchema)
def get_household_profile(
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> HouseholdProfileSchema:
    """Fetch stored household profile for the authenticated session."""
    if not session_id:
        return HouseholdProfileSchema(
            consent_given=False,
            household_size=1,
            daily_commute_km=0.0,
            has_children=False,
            has_elderly=False,
            has_respiratory_risk=False,
        )

    repo = HouseholdRepository(db)
    profile = repo.get_by_session(session_id)
    if not profile or not profile.consent_given:
        return HouseholdProfileSchema(
            consent_given=False,
            household_size=1,
            daily_commute_km=0.0,
            has_children=False,
            has_elderly=False,
            has_respiratory_risk=False,
        )

    return HouseholdProfileSchema(
        city=profile.city,
        household_size=profile.household_size,
        daily_commute_km=profile.daily_commute_km,
        primary_commute_mode=profile.primary_commute_mode,  # type: ignore[arg-type]
        cooking_fuel=profile.cooking_fuel,  # type: ignore[arg-type]
        heating_fuel=profile.heating_fuel,
        room_length_m=profile.room_length_m,
        room_width_m=profile.room_width_m,
        room_height_m=profile.room_height_m,
        existing_purifier_cadr=profile.existing_purifier_cadr,
        has_children=profile.has_children,
        has_elderly=profile.has_elderly,
        has_respiratory_risk=profile.has_respiratory_risk,
        consent_given=True,
    )


@router.delete("/profile")
def delete_household_profile(
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Revoke consent and delete all stored personal household profile data."""
    if not session_id:
        raise HTTPException(
            status_code=401,
            detail="Valid secure session token required to delete household profile.",
        )
    repo = HouseholdRepository(db)
    existing = repo.get_by_session(session_id)
    if existing:
        db.delete(existing)
        db.commit()
    return {"status": "deleted", "consent": "revoked"}


@router.post("/profile", response_model=HouseholdProfileSchema)
def update_household_profile(
    req: HouseholdProfileSchema,
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> HouseholdProfileSchema:
    """Save or update household profile with strict session ownership."""
    if not session_id:
        raise HTTPException(
            status_code=401,
            detail="Valid secure session token required to save household profile.",
        )

    repo = HouseholdRepository(db)
    if not req.consent_given:
        # Option A: Do NOT persist optional household information while consent is false.
        # If an existing profile was previously stored, delete it from the database.
        existing = repo.get_by_session(session_id)
        if existing:
            db.delete(existing)
            db.commit()
        # Compute and return schema ephemerally without persisting sensitive demographics
        return HouseholdProfileSchema(
            consent_given=False,
            household_size=1,
            daily_commute_km=0.0,
            has_children=False,
            has_elderly=False,
            has_respiratory_risk=False,
        )

    repo.upsert_profile(
        session_id=session_id,
        profile_data={
            "city": req.city,
            "household_size": req.household_size,
            "daily_commute_km": req.daily_commute_km,
            "primary_commute_mode": req.primary_commute_mode.value,
            "cooking_fuel": req.cooking_fuel.value,
            "heating_fuel": req.heating_fuel,
            "room_length_m": req.room_length_m,
            "room_width_m": req.room_width_m,
            "room_height_m": req.room_height_m,
            "existing_purifier_cadr": req.existing_purifier_cadr,
            "has_children": req.has_children,
            "has_elderly": req.has_elderly,
            "has_respiratory_risk": req.has_respiratory_risk,
            "consent_given": req.consent_given,
        },
    )
    return req


@router.post("/cadr-analysis", response_model=RoomCleanAirResult)
def calculate_cadr(req: HouseholdProfileSchema) -> RoomCleanAirResult:
    """Perform deterministic room volume and required CADR calculation."""
    return engine.calculate_room_clean_air(
        length_m=req.room_length_m,
        width_m=req.room_width_m,
        height_m=req.room_height_m,
        existing_cadr=req.existing_purifier_cadr,
    )


@router.post("/airshield-workspace", response_model=HouseholdAirShieldResponse)
async def get_airshield_workspace(
    profile: HouseholdProfileSchema,
    language: str = Query("en", description="Output language: en, hi, pa"),
    include_ai_plan: bool = Query(True, description="Whether to invoke Gemini for routine"),
) -> HouseholdAirShieldResponse:
    """Generate complete Home Shield workspace data: room CADR, timeline, hacks, and optional AI routine."""
    room_res = engine.calculate_room_clean_air(
        profile.room_length_m,
        profile.room_width_m,
        profile.room_height_m,
        profile.existing_purifier_cadr,
    )

    # Fetch air quality and forecast
    current_aq = None
    forecasts = []
    try:
        current_aq = await aq_service.get_air_quality(profile.city)
        forecasts = await aq_service.get_hourly_forecast(current_aq.latitude, current_aq.longitude)
    except Exception:
        pass

    timeline = engine.build_ventilation_timeline(forecasts, current_aq.aqi if current_aq else None)
    hacks = engine.get_practical_indoor_hacks()

    ai_plan = None
    ai_meta = None

    if include_ai_plan and ai_service.is_configured and current_aq:
        # If consent is False, strip optional sensitive demographics before invoking AI
        prof_dict = profile.model_dump()
        if not profile.consent_given:
            prof_dict["has_children"] = False
            prof_dict["has_elderly"] = False
            prof_dict["has_respiratory_risk"] = False
            prof_dict["household_size"] = 1
            prof_dict["daily_commute_km"] = 0.0
            prof_dict["primary_commute_mode"] = "unspecified"
            prof_dict["cooking_fuel"] = "unspecified"

        reading_type_str = (
            current_aq.source_type.value
            if hasattr(current_aq.source_type, "value")
            else str(current_aq.source_type)
        )

        prompt = build_household_routine_prompt(
            city=profile.city,
            aqi=current_aq.aqi,
            category=current_aq.category.value,
            dominant_pollutant=current_aq.dominant_pollutant,
            pollutants=[p.model_dump() for p in current_aq.pollutants],
            profile=prof_dict,
            language=language,
            data_source=current_aq.provider,
            reading_type=reading_type_str,
            observed_at=current_aq.observed_at.isoformat() if current_aq.observed_at else None,
            freshness_minutes=current_aq.data_age_minutes,
            is_official_cpcb_naqi=current_aq.is_official_cpcb_naqi,
        )
        try:
            gen_res = await ai_service.generate_content(
                prompt=prompt,
                system_instruction=SYSTEM_INSTRUCTION,
            )
            ai_plan = gen_res.content
            ai_meta = gen_res.metadata.model_dump()
        except ModelGenerationError as exc:
            # Report honest failure in metadata rather than crashing the deterministic workspace
            ai_plan = None
            ai_meta = {
                "status": "error",
                "error": str(exc),
                "attempts": exc.attempts,
            }

    privacy_notice = (
        "Consent granted: Profile saved to your secure session and personalized routine enabled."
        if profile.consent_given
        else "Privacy Notice: Consent not granted. Optional sensitive household demographics are not persisted on server and are not shared with AI providers. Transient CADR sizing and timeline are computed in memory only."
    )

    return HouseholdAirShieldResponse(
        profile=profile,
        room_analysis=room_res,
        ventilation_timeline=timeline,
        practical_hacks=hacks,
        ai_personalized_plan=ai_plan,
        ai_metadata=ai_meta,
        privacy_disclosure=privacy_notice,
    )
