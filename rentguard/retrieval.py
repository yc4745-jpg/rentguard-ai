"""In-memory Semantic RAG with injectable embedding providers."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
from google import genai
from google.genai import types

from .config import Settings
from .schemas import Evidence


@dataclass(frozen=True, slots=True)
class EmbeddingBatch:
    vectors: list[list[float]]
    token_count: int = 0


class EmbeddingProvider(Protocol):
    async def embed(
        self,
        texts: Sequence[str],
        *,
        task_type: str,
    ) -> EmbeddingBatch: ...


class GeminiEmbeddingProvider:
    """Vertex AI Gemini embedding provider with token accounting."""

    def __init__(
        self,
        *,
        model: str | None = None,
        client: Any | None = None,
    ) -> None:
        settings = Settings.from_env()
        self.model = model or settings.embedding_model
        self.dimensions = settings.embedding_dimensions
        self.client = client or genai.Client(
            enterprise=settings.google_genai_use_enterprise,
            project=settings.google_cloud_project,
            location=settings.embedding_location,
            http_options=types.HttpOptions(api_version="v1"),
        )

    async def embed(
        self,
        texts: Sequence[str],
        *,
        task_type: str,
    ) -> EmbeddingBatch:
        _validate_embedding_input(texts)
        response = await self.client.aio.models.embed_content(
            model=self.model,
            contents=list(texts),
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=self.dimensions,
                auto_truncate=False,
            ),
        )
        embeddings = response.embeddings or []
        vectors = [list(item.values or []) for item in embeddings]
        token_count = sum(
            int(getattr(item.statistics, "token_count", 0) or 0)
            for item in embeddings
            if item.statistics is not None
        )
        if token_count == 0:
            usage = getattr(response, "usage_metadata", None)
            if usage is not None:
                token_count = int(
                    getattr(usage, "prompt_token_count", 0)
                    or getattr(usage, "total_token_count", 0)
                    or 0
                )
        return EmbeddingBatch(vectors=vectors, token_count=token_count)


class HashEmbeddingProvider:
    """Stable, model-free vectors for CI only; not a semantic production model."""

    def __init__(self, dimensions: int = 64) -> None:
        if dimensions < 2:
            raise ValueError("dimensions must be at least 2")
        self.dimensions = dimensions

    async def embed(
        self,
        texts: Sequence[str],
        *,
        task_type: str,
    ) -> EmbeddingBatch:
        _validate_embedding_input(texts)
        return EmbeddingBatch(vectors=[self._vector(text) for text in texts])

    def _vector(self, text: str) -> list[float]:
        vector = np.zeros(self.dimensions, dtype=float)
        for token in re.findall(r"[a-z0-9$]+", text.lower()):
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            value = int.from_bytes(digest, "big")
            index = value % self.dimensions
            vector[index] += 1.0 if (value >> 8) % 2 else -1.0
        norm = np.linalg.norm(vector)
        if norm:
            vector /= norm
        return vector.tolist()


@dataclass(frozen=True, slots=True)
class RetrievalHit:
    evidence: Evidence
    score: float


class SemanticIndex:
    """Separate instances represent separate private or policy corpora."""

    def __init__(
        self,
        *,
        corpus: Sequence[Evidence],
        matrix: np.ndarray,
        provider: EmbeddingProvider,
        embedding_tokens: int,
    ) -> None:
        self.corpus = list(corpus)
        self.matrix = matrix
        self.provider = provider
        self.embedding_tokens = embedding_tokens
        self.query_tokens = 0

    @classmethod
    async def build(
        cls,
        corpus: Sequence[Evidence],
        provider: EmbeddingProvider,
    ) -> "SemanticIndex":
        if not corpus:
            raise ValueError("semantic index requires a non-empty corpus")
        ids = [item.id for item in corpus]
        if len(ids) != len(set(ids)):
            raise ValueError("semantic index evidence IDs must be unique")
        batch = await provider.embed(
            [item.text for item in corpus],
            task_type="RETRIEVAL_DOCUMENT",
        )
        matrix = _normalized_matrix(batch.vectors, expected_rows=len(corpus))
        return cls(
            corpus=corpus,
            matrix=matrix,
            provider=provider,
            embedding_tokens=batch.token_count,
        )

    async def search(self, query: str, top_k: int = 5) -> list[RetrievalHit]:
        if not query.strip():
            raise ValueError("retrieval query cannot be empty")
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        batch = await self.provider.embed([query], task_type="RETRIEVAL_QUERY")
        self.query_tokens += batch.token_count
        query_matrix = _normalized_matrix(batch.vectors, expected_rows=1)
        scores = self.matrix @ query_matrix[0]
        ranked = np.argsort(-scores, kind="stable")[: min(top_k, len(self.corpus))]
        return [
            RetrievalHit(evidence=self.corpus[int(index)], score=float(scores[int(index)]))
            for index in ranked
        ]


async def retrieve(
    query: str,
    index: SemanticIndex,
    top_k: int = 5,
) -> list[Evidence]:
    """Public contract returning evidence in similarity order."""
    return [hit.evidence for hit in await index.search(query, top_k=top_k)]


def chunk_evidence(
    evidence: Evidence,
    *,
    chunk_words: int = 350,
    overlap_words: int = 50,
) -> list[Evidence]:
    """Split long evidence while preserving source and locator metadata."""
    if chunk_words < 1:
        raise ValueError("chunk_words must be positive")
    if overlap_words < 0 or overlap_words >= chunk_words:
        raise ValueError("overlap_words must be between 0 and chunk_words - 1")
    words = evidence.text.split()
    if len(words) <= chunk_words:
        return [evidence.model_copy(deep=True)]

    chunks: list[Evidence] = []
    step = chunk_words - overlap_words
    for number, start in enumerate(range(0, len(words), step), start=1):
        section = words[start : start + chunk_words]
        if not section:
            break
        chunks.append(
            evidence.model_copy(
                update={
                    "id": f"{evidence.id}::chunk-{number}",
                    "locator": f"{evidence.locator}, chunk {number}",
                    "text": " ".join(section),
                },
                deep=True,
            )
        )
        if start + chunk_words >= len(words):
            break
    return chunks


def _validate_embedding_input(texts: Sequence[str]) -> None:
    if not texts:
        raise ValueError("embedding input cannot be empty")
    if any(not text.strip() for text in texts):
        raise ValueError("embedding input cannot contain empty text")


def _normalized_matrix(
    vectors: Sequence[Sequence[float]],
    *,
    expected_rows: int,
) -> np.ndarray:
    matrix = np.asarray(vectors, dtype=float)
    if matrix.ndim != 2 or matrix.shape[0] != expected_rows or matrix.shape[1] == 0:
        raise ValueError("embedding provider returned an invalid matrix shape")
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    if np.any(norms == 0):
        raise ValueError("embedding provider returned a zero vector")
    return matrix / norms

