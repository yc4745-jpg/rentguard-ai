import asyncio
from types import SimpleNamespace

import pytest

from rentguard.retrieval import (
    EmbeddingBatch,
    HashEmbeddingProvider,
    OpenAIEmbeddingProvider,
    SemanticIndex,
    chunk_evidence,
    retrieve,
)
from rentguard.schemas import Evidence, SourceType


class MappingEmbeddingProvider:
    def __init__(self, mapping: dict[str, list[float]]) -> None:
        self.mapping = mapping

    async def embed(self, texts):
        return EmbeddingBatch(vectors=[self.mapping[text] for text in texts], token_count=7)


class FakeEmbeddingsResource:
    def __init__(self) -> None:
        self.kwargs = None

    async def create(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(
            data=[
                SimpleNamespace(index=1, embedding=[0.0, 1.0]),
                SimpleNamespace(index=0, embedding=[1.0, 0.0]),
            ],
            usage=SimpleNamespace(prompt_tokens=12),
        )


class FakeOpenAIClient:
    def __init__(self) -> None:
        self.embeddings = FakeEmbeddingsResource()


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


def test_openai_embedding_provider_preserves_input_order_and_usage() -> None:
    client = FakeOpenAIClient()
    provider = OpenAIEmbeddingProvider(model="test-embedding", client=client)
    batch = asyncio.run(provider.embed(["first", "second"]))
    assert batch.vectors == [[1.0, 0.0], [0.0, 1.0]]
    assert batch.token_count == 12
    assert client.embeddings.kwargs == {
        "model": "test-embedding",
        "input": ["first", "second"],
        "encoding_format": "float",
    }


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

