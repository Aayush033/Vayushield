"""Contextual AI Assistant API Endpoint."""

from fastapi import APIRouter, HTTPException

from app.core.exceptions import ModelGenerationError
from app.core.security import sanitize_text
from app.schemas.ai import AIGeneratedContent, AssistantChatRequest
from app.services.ai.gemini_client import GeminiFallbackService
from app.services.ai.prompts import SYSTEM_INSTRUCTION

router = APIRouter(prefix="/assistant", tags=["Contextual AI Assistant"])
ai_service = GeminiFallbackService()


@router.post("/chat", response_model=AIGeneratedContent)
async def chat_with_assistant(req: AssistantChatRequest) -> AIGeneratedContent:
    """Handle interactive user inquiries with contextual grounding in current tab and AQI data."""
    if not ai_service.is_configured:
        raise HTTPException(
            status_code=503,
            detail=(
                "Gemini AI service is not configured. "
                "Set GEMINI_API_KEY in your environment or .env file to enable the assistant."
            ),
        )

    clean_message = sanitize_text(req.message)

    tab_descriptions = {
        "air_pulse": "AIR PULSE: The user is inspecting live Indian air quality metrics, CPCB breakpoints, and pollutant trends.",
        "home_shield": "HOME SHIELD: The user is configuring household protection, CADR air purifier room sizing, and adaptive ventilation timelines.",
        "impact_lab": "IMPACT LAB: The user is comparing sustainable lifestyle habit alternatives (transport, cooking, waste, idling) and deterministic CO2e/PM2.5/INR savings.",
        "community": "COMMUNITY ACTION: The user is managing local clean-air community initiatives, RWA action briefs, and the verified impact ledger.",
    }

    tab_context = tab_descriptions.get(req.context_tab, "General environmental inquiry.")

    lang_instructions = {
        "hi": (
            "CRITICAL LANGUAGE RULE: The user selected Hindi (हिन्दी). You MUST respond ENTIRELY in fluent, clear Hindi using Devanagari script. "
            "Do NOT write in English. All explanations, tips, bullet points, greetings, and advisories must be in Hindi."
        ),
        "pa": (
            "CRITICAL LANGUAGE RULE: The user selected Punjabi (ਪੰਜਾਬੀ). You MUST respond ENTIRELY in fluent, clear Punjabi using Gurmukhi script. "
            "Do NOT write in English. All explanations, tips, bullet points, greetings, and advisories must be in Punjabi."
        ),
        "en": "Respond in clear English.",
    }.get(req.language, "Respond in clear English.")

    # Format recent history if provided
    history_lines = []
    for turn in req.history[-4:]:
        role = turn.get("role", "user")
        txt = sanitize_text(turn.get("content", ""))
        history_lines.append(f"{role.capitalize()}: {txt}")

    history_block = "\n".join(history_lines) if history_lines else "No previous turns."

    client_aqi_label = (
        f"{req.current_aqi} (Unverified client-side telemetry; treat as indicative observation)"
        if req.current_aqi is not None
        else "None (Live NAQI unavailable)"
    )

    prompt = f"""User Context:
- Active Location: {req.city}
- Client-Supplied Air Quality Metric: {client_aqi_label}
- Current Tab Workspace: {tab_context}
- Language Preference: {lang_instructions}

Recent Chat History:
{history_block}

Current User Message:
{clean_message}

Guidance:
1. Provide a direct, practical, and science-grounded response.
2. If the user asks about health precautions, cite official CPCB/MoHFW public health guidelines. Avoid making clinical or medical diagnoses.
3. Keep the answer concise, well-formatted with markdown bullet points if helpful, and immediately useful for winter smog mitigation.
"""

    try:
        return await ai_service.generate_content(
            prompt=prompt,
            system_instruction=SYSTEM_INSTRUCTION,
        )
    except ModelGenerationError as exc:
        raise HTTPException(
            status_code=502,
            detail={"message": str(exc), "attempts": exc.attempts},
        ) from exc
