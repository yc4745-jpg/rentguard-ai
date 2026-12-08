"""Gemini JSON-call adapter for the Investigator and Critic boundaries."""

from __future__ import annotations

from typing import Any
import asyncio
import json

from google import genai
from google.genai import types

from .config import Settings
from .diagnostics import recorded_generate


class ModelResponseError(RuntimeError):
    """Safe diagnostic metadata without prompts, responses, or provider messages."""

    def __init__(self, role: str, reason: str, code: int | None = None):
        self.role = role
        self.reason = reason
        self.code = code if isinstance(code, int) else None
        super().__init__(f"{role}: {reason}")


class GeminiJsonModel:
    """Callable model boundary compatible with Wenyu's bounded agent core."""

    def __init__(
        self,
        *,
        role: str,
        model: str | None = None,
        client: Any | None = None,
    ) -> None:
        settings = Settings.from_env()
        levels = {
            "investigator": settings.investigator_thinking_level,
            "critic": settings.critic_thinking_level,
        }
        if role not in levels:
            raise ValueError("role must be investigator or critic")
        self.role = role
        self.model = model or settings.model_name
        self.thinking_level = levels[role]
        self.client = client or genai.Client(
            enterprise=settings.google_genai_use_enterprise,
            project=settings.google_cloud_project,
            location=settings.google_cloud_location,
            http_options=types.HttpOptions(api_version="v1"),
        )
        self.input_tokens = 0
        self.cached_input_tokens = 0
        self.output_tokens = 0

    async def __call__(self, instructions: str, context: str) -> str:
        failure = "empty response"
        for _attempt in range(2):
            try:
                response = await recorded_generate(self,
                    model=self.model,
                    contents=context,
                    config=types.GenerateContentConfig(
                        system_instruction=instructions,
                        response_mime_type="application/json",
                        thinking_config=types.ThinkingConfig(
                            thinking_level=self.thinking_level,
                        ),
                    ),
                )
            except Exception as exc:
                # One bounded retry for transient service errors only. The pipeline's
                # total deadline still applies; authentication errors fail immediately.
                if _attempt == 0 and getattr(exc, "code", None) in {429, 500, 502, 503, 504}:
                    await asyncio.sleep(0.3)
                    continue
                raise ModelResponseError(
                    self.role, "provider request failed", getattr(exc, "code", None)
                ) from exc
            usage = getattr(response, "usage_metadata", None)
            if usage is not None:
                self.input_tokens += int(getattr(usage, "prompt_token_count", 0) or 0)
                self.cached_input_tokens += int(
                    getattr(usage, "cached_content_token_count", 0) or 0
                )
                self.output_tokens += int(
                    getattr(usage, "candidates_token_count", 0) or 0
                )
            if response.text:
                try:
                    parsed = json.loads(response.text)
                    if isinstance(parsed, dict):
                        return response.text
                    failure = "non-object JSON"
                except (ValueError, TypeError):
                    failure = "invalid JSON"
            else:
                failure = "empty response"
        raise ModelResponseError(self.role, failure + " after one retry")
