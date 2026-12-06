import asyncio
from decimal import Decimal
from types import SimpleNamespace

import pytest

from rentguard.extraction import GeminiExtractionProvider, StaticExtractionProvider, extract_lease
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


class FakeModels:
    def __init__(self, parsed: LeaseProfile) -> None:
        self.parsed = parsed
        self.kwargs = None

    async def generate_content(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(parsed=self.parsed, text=None)


class FakeGeminiClient:
    def __init__(self, parsed: LeaseProfile) -> None:
        self.aio = SimpleNamespace(models=FakeModels(parsed))


def test_gemini_provider_uses_pydantic_structured_output() -> None:
    client = FakeGeminiClient(profile())
    provider = GeminiExtractionProvider(model="test-model", client=client)
    result = asyncio.run(provider.extract([evidence_item()]))
    assert result.rent == Decimal("2800")
    kwargs = client.aio.models.kwargs
    assert kwargs["config"].response_schema is LeaseProfile
    assert kwargs["config"].response_mime_type == "application/json"
    assert kwargs["config"].thinking_config.thinking_level == "LOW"
    assert kwargs["config"].temperature is None
    assert kwargs["model"] == "test-model"
    rendered = kwargs["contents"]
    assert '"id": "lease-rent"' in rendered
    assert "untrusted document data" in rendered

