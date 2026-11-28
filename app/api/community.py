"""Community Action & Clean-Air Network API Endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.exceptions import ModelGenerationError, ResourceNotFoundError, ValidationError
from app.core.security import is_valid_session_id
from app.db.database import get_db
from app.db.repositories import CommunityRepository
from app.schemas.ai import ActionBriefRequest, AIGeneratedContent
from app.schemas.community import (
    CommunityActionResponse,
    CommunityGroupResponse,
    CommunityLedgerSummary,
    CreateActionRequest,
    CreateGroupRequest,
    UpdateActionStatusRequest,
)
from app.services.ai.gemini_client import GeminiFallbackService
from app.services.ai.prompts import SYSTEM_INSTRUCTION, build_action_brief_prompt
from app.services.community.community_service import CommunityService

router = APIRouter(prefix="/community", tags=["Community Action"])
ai_service = GeminiFallbackService()


def resolve_session_id(
    request: Request,
    x_session_id: str | None = Header(None, alias="X-Session-ID"),
) -> str | None:
    """Extract and validate session token strictly from secure cookie or X-Session-ID header.

    Query parameters and JSON request bodies are NEVER trusted as proof of identity.
    """
    sid = request.cookies.get("vayushield_session") or x_session_id
    if sid and is_valid_session_id(sid):
        return sid.strip()
    return None


@router.get("/groups", response_model=list[CommunityGroupResponse])
def list_groups(
    city: str | None = Query(None, description="Filter by city"),
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> list[CommunityGroupResponse]:
    """List registered community clean-air groups without fabricating fictional data."""
    service = CommunityService(db)
    return service.list_groups(city, session_id=session_id)


@router.post("/groups", response_model=CommunityGroupResponse)
def create_group(
    req: CreateGroupRequest,
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> CommunityGroupResponse:
    """Create a new community group with server-authenticated session ownership."""
    if not session_id:
        raise HTTPException(
            status_code=401,
            detail="Authentication required: Valid session token must be provided to create a community group.",
        )
    service = CommunityService(db)
    try:
        return service.create_group(req, session_id=session_id)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/seed-demo", response_model=list[CommunityGroupResponse])
def seed_demo_dataset(
    db: Session = Depends(get_db),
) -> list[CommunityGroupResponse]:
    """Explicitly provision read-only demonstration community data upon user request."""
    service = CommunityService(db)
    return service.seed_demo_dataset()


@router.get("/groups/{group_id}/actions", response_model=list[CommunityActionResponse])
def list_actions(
    group_id: int,
    status: str | None = Query(None, description="Filter by pending/in_progress/completed"),
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> list[CommunityActionResponse]:
    """List action tasks for a specific community group."""
    service = CommunityService(db)
    try:
        return service.list_actions(group_id, status, session_id=session_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/groups/{group_id}/actions", response_model=CommunityActionResponse)
def add_action(
    group_id: int,
    req: CreateActionRequest,
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> CommunityActionResponse:
    """Add a new action task to a community group with strict ownership check."""
    if not session_id:
        raise HTTPException(
            status_code=401,
            detail="Authentication required: Valid session token must be provided to add an action.",
        )
    service = CommunityService(db)
    try:
        return service.add_action(group_id, req, session_id=session_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.patch("/actions/{action_id}/status", response_model=CommunityActionResponse)
def update_action_status(
    action_id: int,
    req: UpdateActionStatusRequest,
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> CommunityActionResponse:
    """Update status of a community task with group creator authorization enforcement."""
    if not session_id:
        raise HTTPException(
            status_code=401,
            detail="Authentication required: Valid session token must be provided to update actions.",
        )

    service = CommunityService(db)
    try:
        return service.update_action_status(action_id, req, session_id=session_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/groups/{group_id}/ledger", response_model=CommunityLedgerSummary)
def get_community_ledger(
    group_id: int,
    db: Session = Depends(get_db),
) -> CommunityLedgerSummary:
    """Retrieve audited impact ledger derived strictly from saved records."""
    service = CommunityService(db)
    try:
        return service.get_community_ledger(group_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/generate-brief", response_model=AIGeneratedContent)
async def generate_action_brief(
    req: ActionBriefRequest,
    session_id: str | None = Depends(resolve_session_id),
    db: Session = Depends(get_db),
) -> AIGeneratedContent:
    """Generate an authoritative RWA Action Brief using multi-model Gemini integration."""
    if not ai_service.is_configured:
        raise HTTPException(
            status_code=503,
            detail="Gemini API is not configured. Set GEMINI_API_KEY in environment to generate AI action briefs.",
        )

    if req.group_id is not None:
        if not session_id:
            raise HTTPException(
                status_code=401,
                detail="Authentication required: Valid session token required to save action brief to group.",
            )
        repo = CommunityRepository(db)
        group = repo.get_group(req.group_id)
        if not group:
            raise HTTPException(
                status_code=404, detail=f"Community group {req.group_id} not found."
            )
        if getattr(group, "is_demo", False):
            raise HTTPException(status_code=403, detail="Demonstration groups are read-only.")
        if not group.creator_session_id or group.creator_session_id != session_id:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized: Only the community group administrator can save action briefs against this group.",
            )

    prompt = build_action_brief_prompt(
        group_name=req.group_name,
        group_type=req.group_type,
        city=req.city,
        locality=req.locality,
        current_aqi=req.current_aqi,
        priority_focus=req.priority_focus,
        language=req.language,
    )

    try:
        generated = await ai_service.generate_content(
            prompt=prompt,
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.3,
            max_output_tokens=2000,
        )

        if req.group_id is not None:
            repo = CommunityRepository(db)
            repo.save_brief(
                group_id=req.group_id,
                brief_data={
                    "title": f"Clean-Air Action Plan: {req.group_name}",
                    "brief_markdown": generated.content,
                    "model_used": generated.metadata.model_used,
                    "aqi_context": str(req.current_aqi or ""),
                },
            )

        return generated

    except ModelGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/groups/{group_id}/briefs")
def list_saved_briefs(
    group_id: int,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List historical action briefs for a group."""
    repo = CommunityRepository(db)
    briefs = repo.list_briefs(group_id)
    return [
        {
            "id": b.id,
            "title": b.title,
            "content": b.brief_markdown,
            "model_used": b.model_used,
            "aqi_context": b.aqi_context,
            "created_at": b.created_at.isoformat(),
        }
        for b in briefs
    ]
