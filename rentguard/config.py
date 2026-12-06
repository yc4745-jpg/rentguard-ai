"""Runtime configuration read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    model_name: str
    embedding_model: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            model_name=os.getenv("MODEL_NAME", "gpt-6-luna"),
            embedding_model=os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"),
        )

