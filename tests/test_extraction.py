import asyncio
from decimal import Decimal
from types import SimpleNamespace

import pytest

from rentguard.extraction import OpenAIExtractionProvider, StaticExtractionProvider, extract_lease
from rentguard.schemas import Evidence, FeeCategory, FeeItem, LeaseProfile, SourceType


def evidence_item(item_id: str = "lease-rent") -> Evidence:
    return Evidence(
        id=item_id,
        source_type=SourceType.LEASE,
        source_name="Synthetic lease",
        locator="page 1",
        text="Monthly rent is $2,800.",
    )


def profile(item_id: str = "lease-rent") -> LeaseProfile:
    return LeaseProfile(
        rent=Decimal("2800"),
        term_months=12,
        fees=[
            FeeItem(
                name="Base rent",
                amount=Decimal("2800"),
                category=FeeCategory.MONTHLY,
                evidence_ids=[item_id],
            )
        ],
        evidence_ids=[item_id],
    )


def test_static_provider_returns_validated_copy() -> None:
    original = profile()
    result = asyncio.run(extract_lease([evidence_item()], StaticExtractionProvider(original)))
    assert result.rent == Decimal("2800")
    assert result is not original


def test_extraction_rejects_unknown_evidence_links() -> None:
    provider = StaticExtractionProvider(profile("invented-id"))
    with pytest.raises(ValueError, match="unknown evidence IDs"):
        asyncio.run(extract_lease([evidence_item()], provider))


def test_extraction_requires_evidence() -> None:
    with pytest.raises(ValueError, match="at least one evidence"):
        asyncio.run(extract_lease([], StaticExtractionProvider(LeaseProfile())))


class FakeResponses:
    def __init__(self, parsed: LeaseProfile) -> None:
        self.parsed = parsed
        self.kwargs = None

    async def parse(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(output_parsed=self.parsed)


class FakeOpenAIClient:
    def __init__(self, parsed: LeaseProfile) -> None:
        self.responses = FakeResponses(parsed)


def test_openai_provider_uses_pydantic_structured_output() -> None:
    client = FakeOpenAIClient(profile())
    provider = OpenAIExtractionProvider(model="test-model", client=client)
    result = asyncio.run(provider.extract([evidence_item()]))
    assert result.rent == Decimal("2800")
    assert client.responses.kwargs["text_format"] is LeaseProfile
    assert client.responses.kwargs["model"] == "test-model"
    rendered = client.responses.kwargs["input"][1]["content"]
    assert '"id": "lease-rent"' in rendered
    assert "untrusted document data" in rendered

