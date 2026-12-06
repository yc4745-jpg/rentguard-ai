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
    embedding_model: str
    embedding_dimensions: int

    def __post_init__(self) -> None:
        if not self.google_cloud_project.strip():
            raise ValueError("GOOGLE_CLOUD_PROJECT cannot be empty")
        if not self.google_cloud_location.strip():
            raise ValueError("GOOGLE_CLOUD_LOCATION cannot be empty")
        if self.embedding_dimensions < 1:
            raise ValueError("EMBEDDING_DIMENSIONS must be positive")

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            google_cloud_project=os.getenv("GOOGLE_CLOUD_PROJECT", "commonground-nyc"),
            google_cloud_location=os.getenv("GOOGLE_CLOUD_LOCATION", "global"),
            google_genai_use_enterprise=_env_bool("GOOGLE_GENAI_USE_ENTERPRISE", True),
            model_name=os.getenv("MODEL_NAME", "gemini-2.5-flash"),
            embedding_model=os.getenv("EMBEDDING_MODEL", "gemini-embedding-001"),
            embedding_dimensions=int(os.getenv("EMBEDDING_DIMENSIONS", "768")),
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

