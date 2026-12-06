import asyncio
from types import SimpleNamespace

import pytest

from rentguard.retrieval import (
    EmbeddingBatch,
    GeminiEmbeddingProvider,
    HashEmbeddingProvider,
    SemanticIndex,
    chunk_evidence,
    retrieve,
)
from rentguard.schemas import Evidence, SourceType


class MappingEmbeddingProvider:
    def __init__(self, mapping: dict[str, list[float]]) -> None:
        self.mapping = mapping
        self.task_types = []

    async def embed(self, texts, *, task_type):
        self.task_types.append(task_type)
        return EmbeddingBatch(vectors=[self.mapping[text] for text in texts], token_count=7)


class FakeModels:
    def __init__(self) -> None:
        self.kwargs = None

    async def embed_content(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(
            embeddings=[
                SimpleNamespace(values=[1.0, 0.0], statistics=SimpleNamespace(token_count=5)),
                SimpleNamespace(values=[0.0, 1.0], statistics=SimpleNamespace(token_count=7)),
            ],
        )


class FakeGeminiClient:
    def __init__(self) -> None:
        self.aio = SimpleNamespace(models=FakeModels())


class UsageOnlyModels:
    async def embed_content(self, **kwargs):
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[1.0], statistics=None)],
            usage_metadata=SimpleNamespace(prompt_token_count=9, total_token_count=9),
        )


class UsageOnlyGeminiClient:
    def __init__(self) -> None:
        self.aio = SimpleNamespace(models=UsageOnlyModels())


def item(item_id: str, text: str) -> Evidence:
    return Evidence(
        id=item_id,
        source_type=SourceType.LEASE,
        source_name="Synthetic lease",
        locator="page 1",
        text=text,
    )


def test_semantic_index_ranks_by_cosine_similarity() -> None:
    corpus = [item("heat", "heat and hot water"), item("pet", "pet fee")]
    provider = MappingEmbeddingProvider(
        {
            "heat and hot water": [1.0, 0.0],
            "pet fee": [0.0, 1.0],
            "heating problem": [0.9, 0.1],
        }
    )
    index = asyncio.run(SemanticIndex.build(corpus, provider))
    results = asyncio.run(retrieve("heating problem", index, top_k=2))
    assert [result.id for result in results] == ["heat", "pet"]
    assert index.embedding_tokens == 7
    assert provider.task_types == ["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]


def test_gemini_embedding_provider_preserves_input_order_and_usage() -> None:
    client = FakeGeminiClient()
    provider = GeminiEmbeddingProvider(model="test-embedding", client=client)
    batch = asyncio.run(
        provider.embed(["first", "second"], task_type="RETRIEVAL_DOCUMENT")
    )
    assert batch.vectors == [[1.0, 0.0], [0.0, 1.0]]
    assert batch.token_count == 12
    kwargs = client.aio.models.kwargs
    assert kwargs["model"] == "test-embedding"
    assert kwargs["contents"] == ["first", "second"]
    assert kwargs["config"].task_type == "RETRIEVAL_DOCUMENT"
    assert kwargs["config"].output_dimensionality == 768


def test_gemini_embedding_provider_falls_back_to_response_usage() -> None:
    provider = GeminiEmbeddingProvider(
        model="test-embedding",
        client=UsageOnlyGeminiClient(),
    )
    batch = asyncio.run(provider.embed(["first"], task_type="RETRIEVAL_DOCUMENT"))
    assert batch.token_count == 9


def test_private_and_policy_indexes_remain_separate() -> None:
    provider = HashEmbeddingProvider()
    private = asyncio.run(SemanticIndex.build([item("private", "monthly facility fee")], provider))
    policy_item = item("policy", "official tenant guidance").model_copy(
        update={"source_type": SourceType.POLICY}
    )
    policy = asyncio.run(SemanticIndex.build([policy_item], provider))
    assert asyncio.run(retrieve("fee", private))[0].id == "private"
    assert asyncio.run(retrieve("guidance", policy))[0].id == "policy"


def test_chunking_preserves_metadata_and_overlap() -> None:
    original = item("lease", "one two three four five six seven")
    chunks = chunk_evidence(original, chunk_words=4, overlap_words=1)
    assert [chunk.id for chunk in chunks] == ["lease::chunk-1", "lease::chunk-2"]
    assert chunks[0].text == "one two three four"
    assert chunks[1].text == "four five six seven"
    assert chunks[1].locator == "page 1, chunk 2"


def test_index_rejects_zero_vectors() -> None:
    provider = MappingEmbeddingProvider({"empty-vector": [0.0, 0.0]})
    with pytest.raises(ValueError, match="zero vector"):
        asyncio.run(SemanticIndex.build([item("bad", "empty-vector")], provider))

