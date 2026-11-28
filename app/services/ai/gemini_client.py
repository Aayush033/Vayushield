"""VayuShield AI Multi-Model Gemini Client with Real Fallbacks & Telemetry."""

import asyncio
import time

from google import genai
from google.genai import types

from app.config import get_settings
from app.core.exceptions import ModelGenerationError
from app.core.logging import get_logger
from app.schemas.ai import AIGeneratedContent, AIResponseMetadata, ModelAttemptTelemetry
from app.services.ai.model_registry import get_candidate_models, is_transient_error

logger = get_logger("ai.gemini_client")


class GeminiFallbackService:
    """Manages sequential multi-model GenAI generation with exact attribution and latency telemetry."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._api_key = self.settings.gemini_api_key.strip()
        self._client: genai.Client | None = None

        if self._api_key:
            try:
                self._client = genai.Client(api_key=self._api_key)
            except Exception as exc:
                logger.error(f"Failed to initialize Google GenAI Client: {exc}")
                self._client = None

    @property
    def is_configured(self) -> bool:
        """Return True if Gemini API key is configured."""
        return bool(self._api_key and self._client)

    @staticmethod
    def _extract_response_text(response: object) -> str:
        """Extract generated string from SDK response."""
        if hasattr(response, "text") and response.text:
            return str(response.text).strip()
        if hasattr(response, "candidates") and response.candidates:
            first_cand = response.candidates[0]
            if hasattr(first_cand, "content") and hasattr(first_cand.content, "parts"):
                parts = [
                    str(p.text) for p in first_cand.content.parts if hasattr(p, "text") and p.text
                ]
                return "\n".join(parts).strip()
        return ""

    async def _attempt_model_call(
        self,
        model_id: str,
        prompt: str,
        system_instruction: str | None,
        temperature: float,
        max_output_tokens: int,
    ) -> tuple[str, str | None]:
        """Invoke single candidate model with timeout, removing unsupported sampling parameters for Gemini 3.6+ models."""
        is_gemini_3x = any(v in model_id.lower() for v in ("3.6", "3.8", "gemini-3"))
        if is_gemini_3x:
            # Omit custom temperature, top_p, top_k for Gemini 3.6 and later models
            config = types.GenerateContentConfig(
                max_output_tokens=max_output_tokens,
            )
        else:
            config = types.GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            )
        if system_instruction:
            config.system_instruction = system_instruction

        timeout_s = self.settings.gemini_timeout_seconds
        assert self._client is not None

        response = await asyncio.wait_for(
            self._client.aio.models.generate_content(
                model=model_id,
                contents=prompt,
                config=config,
            ),
            timeout=timeout_s,
        )

        content = self._extract_response_text(response)
        if not content:
            raise ModelGenerationError(
                f"Model '{model_id}' returned an empty response.",
                is_transient=True,
            )

        provider_version = getattr(response, "model_version", None)
        return content, provider_version

    async def generate_content(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.4,
        max_output_tokens: int = 1500,
    ) -> AIGeneratedContent:
        """Execute text generation with sequential model fallback across configured candidate models."""
        if not self.is_configured:
            raise ModelGenerationError(
                "Gemini API key is not configured. "
                "Please configure GEMINI_API_KEY in your environment or .env file.",
                attempts=[],
                is_transient=False,
            )

        candidates = get_candidate_models() or ["gemini-3.8-flash"]
        primary_model = candidates[0]
        attempts: list[ModelAttemptTelemetry] = []
        total_start = time.perf_counter()

        for idx, model_id in enumerate(candidates):
            model_start = time.perf_counter()
            logger.info(
                f"Initiating GenAI attempt {idx + 1}/{len(candidates)} using model '{model_id}'"
            )

            try:
                content, version = await self._attempt_model_call(
                    model_id, prompt, system_instruction, temperature, max_output_tokens
                )
                latency_ms = max(1, int((time.perf_counter() - model_start) * 1000))
                total_latency_ms = max(1, int((time.perf_counter() - total_start) * 1000))

                attempts.append(
                    ModelAttemptTelemetry(
                        model=model_id,
                        latency_ms=latency_ms,
                        status="success",
                    )
                )

                metadata = AIResponseMetadata(
                    model_requested=primary_model,
                    model_used=model_id,
                    provider_version=version,
                    latency_ms=latency_ms,
                    total_latency_ms=total_latency_ms,
                    fallback_used=(model_id != primary_model),
                    attempts=attempts,
                    status="success",
                )
                return AIGeneratedContent(content=content, metadata=metadata)

            except Exception as exc:
                latency_ms = max(1, int((time.perf_counter() - model_start) * 1000))
                err_msg = str(exc)
                transient = is_transient_error(exc)

                attempts.append(
                    ModelAttemptTelemetry(
                        model=model_id,
                        latency_ms=latency_ms,
                        status="failed",
                        error_message=err_msg[:250],
                        error_type=type(exc).__name__,
                    )
                )

                if not transient:
                    raise ModelGenerationError(
                        f"Permanent upstream failure from model '{model_id}': {err_msg}",
                        attempts=[a.model_dump() for a in attempts],
                        is_transient=False,
                    ) from exc

                if idx < len(candidates) - 1:
                    logger.info(f"Cascading to next fallback after failure of '{model_id}'...")
                    continue

        total_latency_ms = max(1, int((time.perf_counter() - total_start) * 1000))
        raise ModelGenerationError(
            f"All {len(candidates)} candidate models exhausted after {total_latency_ms}ms.",
            attempts=[a.model_dump() for a in attempts],
            is_transient=True,
        )
