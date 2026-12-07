"""Gemini JSON-call adapter for the Investigator and Critic boundaries."""

from __future__ import annotations

from typing import Any

from google import genai
from google.genai import types

from .config import Settings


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
        for _attempt in range(2):
            response = await self.client.aio.models.generate_content(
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
                return response.text
        raise RuntimeError(f"{self.role} returned no JSON text after retry")
