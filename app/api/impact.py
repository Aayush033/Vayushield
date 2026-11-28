"""Impact Lab Simulation API Endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.exceptions import ModelGenerationError, ResourceNotFoundError, ValidationError
from app.core.security import is_valid_session_id
from app.db.database import get_db
from app.db.repositories import ImpactScenarioRepository
from app.schemas.ai import AIGeneratedContent
from app.schemas.impact import (
    CalculateImpactRequest,
    HabitCategory,
    HabitImpactResult,
    HabitSwapDefinition,
)
from app.services.ai.gemini_client import GeminiFallbackService
from app.services.ai.prompts import SYSTEM_INSTRUCTION, build_impact_explanation_prompt
from app.services.impact.impact_engine import ImpactEngine

router = APIRouter(prefix="/impact", tags=["Impact Lab"])
impact_engine = ImpactEngine()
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


class ExplainImpactRequest(BaseModel):
    """Request payload for GenAI explanation of deterministic results."""

    swap_id: str
    monthly_units: float
    city: str | None = None
    language: str = "en"


class SaveScenarioRequest(BaseModel):
    """Payload to save an impact scenario.

    Note: Impact metrics (co2e, pm25, inr) are strictly recomputed on the backend
    to prevent client-side data tampering.
    """

    swap_id: str
    activity_quantity: float
    city: str | None = None
    notes: str = ""
    # Optional client suggestions (will be validated and overwritten by backend calculation)
    alternative_id: str | None = None
    co2e_avoided_kg_month: float | None = None
    pm25_avoided_g_month: float | None = None
    inr_saved_month: float | None = None


@router.get("/swaps", response_model=list[HabitSwapDefinition])
def list_swaps(
    category: HabitCategory | None = Query(None, description="Filter by habit category"),
    city: str | None = Query(None, description="Optional city to filter applicable alternatives"),
) -> list[HabitSwapDefinition]:
    """List registered sustainable habit alternatives, optionally filtered by city availability."""
    return impact_engine.list_swaps(category=category, city=city)


@router.post("/calculate", response_model=HabitImpactResult)
def calculate_habit_impact(req: CalculateImpactRequest) -> HabitImpactResult:
    """Execute deterministic environmental and monetary impact calculation with city enforcement."""
    try:
        return impact_engine.calculate_swap(
            swap_id=req.swap_id,
            monthly_units=req.monthly_units,
            user_fuel_price_inr=req.user_fuel_price_inr,
            city=req.city,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/explain", response_model=AIGeneratedContent)
async def explain_impact_results(req: ExplainImpactRequest) -> AIGeneratedContent:
    """Provide real, science-grounded explanation of calculated savings via Gemini."""
    if not ai_service.is_configured:
        raise HTTPException(
            status_code=503,
            detail="Gemini API is not configured. Set GEMINI_API_KEY in environment to generate AI explanations.",
        )

    try:
        result = impact_engine.calculate_swap(req.swap_id, req.monthly_units, city=req.city)
    except (ResourceNotFoundError, ValidationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    cat_str = result.category.value if hasattr(result.category, "value") else str(result.category)
    prompt = build_impact_explanation_prompt(
        swap_title=result.title,
        category=cat_str,
        monthly_units=result.monthly_units,
        unit_label=result.unit_label,
        co2e_avoided_kg=result.co2e_avoided_kg_month,
        pm25_avoided_g=result.pm25_avoided_g_month,
        inr_saved=result.inr_saved_month,
        assumptions=result.assumptions,
        language=req.language,
    )

    try:
        return await ai_service.generate_content(
            prompt=prompt,
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.3,
            max_output_tokens=1500,
        )
    except ModelGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/saved")
def list_saved_scenarios(
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List saved scenarios for the authenticated session."""
    if not session_id:
        return []

    repo = ImpactScenarioRepository(db)
    items = repo.list_by_session(session_id)
    return [
        {
            "id": s.id,
            "habit_id": s.habit_id,
            "alternative_id": s.alternative_id,
            "activity_quantity": s.activity_quantity,
            "co2e_avoided_kg_month": s.co2e_avoided_kg_month,
            "pm25_avoided_g_month": s.pm25_avoided_g_month,
            "inr_saved_month": s.inr_saved_month,
            "notes": s.notes,
            "created_at": s.created_at.isoformat(),
        }
        for s in items
    ]


@router.post("/save")
def save_scenario(
    req: SaveScenarioRequest,
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Persist a simulated scenario with strictly authoritative backend recomputation."""
    if not session_id:
        raise HTTPException(
            status_code=401,
            detail="Valid secure session token required to save scenarios.",
        )

    # Recompute all impact metrics on backend to prevent client tampering
    try:
        calculated = impact_engine.calculate_swap(req.swap_id, req.activity_quantity, city=req.city)
    except (ResourceNotFoundError, ValidationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    repo = ImpactScenarioRepository(db)
    scenario_data = {
        "habit_id": calculated.swap_id,
        "alternative_id": calculated.swap_id,
        "activity_quantity": req.activity_quantity,
        "co2e_avoided_kg_month": calculated.co2e_avoided_kg_month,
        "pm25_avoided_g_month": calculated.pm25_avoided_g_month,
        "inr_saved_month": calculated.inr_saved_month,
        "notes": req.notes,
    }
    item = repo.save_scenario(session_id, scenario_data)
    return {"status": "saved", "id": item.id}


@router.delete("/saved/{scenario_id}")
def delete_saved_scenario(
    scenario_id: int,
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Delete a saved scenario with ownership verification."""
    if not session_id:
        raise HTTPException(
            status_code=401,
            detail="Valid secure session token required.",
        )

    repo = ImpactScenarioRepository(db)
    ok = repo.delete_scenario(scenario_id, session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Scenario not found or unauthorized.")
    return {"status": "deleted", "id": scenario_id}
