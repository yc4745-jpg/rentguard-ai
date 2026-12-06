import asyncio
from decimal import Decimal
from types import SimpleNamespace

import pytest

from rentguard.costs import calculate_cost, cost_profile_from_lease, to_cost_breakdown
from rentguard.extraction import (
    GeminiExtractionProvider,
    GeminiQuickExtractionProvider,
    QuickLeaseProfile,
    StaticExtractionProvider,
    extract_lease,
)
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


def test_unknown_tenant_paid_electricity_is_reconciled_and_marks_cost_partial() -> None:
    evidence = [
        evidence_item(),
        Evidence(
            id="lease-electricity",
            source_type=SourceType.LEASE,
            source_name="Synthetic lease",
            locator="line 2",
            text="The tenant pays electricity, but this document does not state an amount.",
        ),
    ]
    extracted = asyncio.run(extract_lease(evidence, StaticExtractionProvider(profile())))
    electricity = next(fee for fee in extracted.fees if fee.name == "Electricity")
    assert electricity.amount is None
    assert electricity.category == FeeCategory.MONTHLY
    assert electricity.evidence_ids == ["lease-electricity"]

    cost_profile, unknown = cost_profile_from_lease(extracted)
    costs = to_cost_breakdown(calculate_cost(cost_profile), unknown)
    assert costs.monthly_is_partial is True
    assert costs.complete is False
    assert [fee.name for fee in costs.unknown_fees] == ["Electricity"]


def test_reconciliation_does_not_duplicate_existing_utility_fee() -> None:
    existing = profile().model_copy(deep=True)
    existing.fees.append(FeeItem(
        name="Electricity",
        amount=None,
        category=FeeCategory.MONTHLY,
        evidence_ids=["lease-electricity"],
    ))
    evidence = [
        evidence_item(),
        Evidence(
            id="lease-electricity",
            source_type=SourceType.LEASE,
            source_name="Synthetic lease",
            locator="line 2",
            text="The tenant pays electricity; the amount is not stated.",
        ),
    ]
    extracted = asyncio.run(extract_lease(evidence, StaticExtractionProvider(existing)))
    assert sum(fee.name == "Electricity" for fee in extracted.fees) == 1


def test_included_utility_is_not_added_as_unknown_obligation() -> None:
    evidence = [
        evidence_item(),
        Evidence(
            id="lease-electricity",
            source_type=SourceType.LEASE,
            source_name="Synthetic lease",
            locator="line 2",
            text="Electricity is included in the rent; the tenant is not responsible.",
        ),
    ]
    extracted = asyncio.run(extract_lease(evidence, StaticExtractionProvider(profile())))
    assert all(fee.name != "Electricity" for fee in extracted.fees)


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


def test_quick_provider_uses_minimal_schema_and_low_thinking() -> None:
    quick = QuickLeaseProfile(
        rent=Decimal("2800"),
        rent_evidence_ids=["lease-rent"],
        term_months=12,
        evidence_ids=["lease-rent"],
    )
    client = FakeGeminiClient(quick)
    provider = GeminiQuickExtractionProvider(model="test-model", client=client)
    result = asyncio.run(provider.extract([evidence_item()]))
    assert result.rent == Decimal("2800")
    kwargs = client.aio.models.kwargs
    assert kwargs["config"].response_schema is QuickLeaseProfile
    assert kwargs["config"].thinking_config.thinking_level == "LOW"

