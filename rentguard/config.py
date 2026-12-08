"""Runtime configuration read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    google_cloud_project: str
    google_cloud_location: str
    google_genai_use_enterprise: bool
    model_name: str
    extraction_thinking_level: str
    investigator_thinking_level: str
    critic_thinking_level: str
    embedding_model: str
    embedding_location: str
    embedding_dimensions: int
    extraction_timeout_seconds: float
    fallback_extraction_timeout_seconds: float
    agent_timeout_seconds: float
    pipeline_timeout_seconds: float = 270.0

    def __post_init__(self) -> None:
        if not self.google_cloud_project.strip():
            raise ValueError("GOOGLE_CLOUD_PROJECT cannot be empty")
        if not self.google_cloud_location.strip():
            raise ValueError("GOOGLE_CLOUD_LOCATION cannot be empty")
        if not self.embedding_location.strip():
            raise ValueError("EMBEDDING_LOCATION cannot be empty")
        if self.embedding_dimensions < 1:
            raise ValueError("EMBEDDING_DIMENSIONS must be positive")
        if self.extraction_timeout_seconds <= 0:
            raise ValueError("EXTRACTION_TIMEOUT_SECONDS must be positive")
        if self.fallback_extraction_timeout_seconds <= 0:
            raise ValueError("FALLBACK_EXTRACTION_TIMEOUT_SECONDS must be positive")
        if self.agent_timeout_seconds <= 0:
            raise ValueError("AGENT_TIMEOUT_SECONDS must be positive")
        if self.pipeline_timeout_seconds <= 0 or self.pipeline_timeout_seconds > 270:
            raise ValueError("PIPELINE_TIMEOUT_SECONDS must be positive and at most 270")
        allowed_levels = {"LOW", "MEDIUM", "HIGH"}
        for field_name in (
            "extraction_thinking_level",
            "investigator_thinking_level",
            "critic_thinking_level",
        ):
            if getattr(self, field_name) not in allowed_levels:
                raise ValueError(f"{field_name.upper()} must be LOW, MEDIUM, or HIGH")

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            google_cloud_project=os.getenv("GOOGLE_CLOUD_PROJECT", "commonground-nyc"),
            google_cloud_location=os.getenv("GOOGLE_CLOUD_LOCATION", "global"),
            google_genai_use_enterprise=_env_bool("GOOGLE_GENAI_USE_ENTERPRISE", True),
            model_name=os.getenv("MODEL_NAME", "gemini-3.8-flash"),
            extraction_thinking_level=os.getenv(
                "EXTRACTION_THINKING_LEVEL", "LOW"
            ).upper(),
            investigator_thinking_level=os.getenv(
                "INVESTIGATOR_THINKING_LEVEL", "MEDIUM"
            ).upper(),
            critic_thinking_level=os.getenv("CRITIC_THINKING_LEVEL", "HIGH").upper(),
            embedding_model=os.getenv("EMBEDDING_MODEL", "gemini-embedding-001"),
            embedding_location=os.getenv("EMBEDDING_LOCATION", "us-central1"),
            embedding_dimensions=int(os.getenv("EMBEDDING_DIMENSIONS", "768")),
            extraction_timeout_seconds=float(
                os.getenv("EXTRACTION_TIMEOUT_SECONDS", "70")
            ),
            fallback_extraction_timeout_seconds=float(
                os.getenv("FALLBACK_EXTRACTION_TIMEOUT_SECONDS", "25")
            ),
            agent_timeout_seconds=float(os.getenv("AGENT_TIMEOUT_SECONDS", "180")),
            pipeline_timeout_seconds=float(os.getenv("PIPELINE_TIMEOUT_SECONDS", "270")),
        )


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean value")

