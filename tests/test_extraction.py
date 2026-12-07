import asyncio
import json
from decimal import Decimal
from types import SimpleNamespace

import pytest

from rentguard.costs import calculate_cost, cost_profile_from_lease, to_cost_breakdown
from rentguard.extraction import (
    GeminiExtractionProvider,
    GeminiQuickExtractionProvider,
    QuickLeaseProfile,
    StaticExtractionProvider,
    extract_deterministic_minimum,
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


def test_deterministic_minimum_recovers_hud_term_and_blank_fields() -> None:
    evidence = [
        Evidence(
            id="lease-page-1",
            source_type=SourceType.LEASE,
            source_name="HUD model lease",
            locator="page 1",
            text=(
                "3. Length of Time (Term) For a term of one year commencing on "
                "term start date."
            ),
        ),
        Evidence(
            id="lease-page-2",
            source_type=SourceType.LEASE,
            source_name="HUD model lease",
            locator="page 2",
            text="7. Security Deposit Amount: $____________________.",
        ),
        Evidence(
            id="lease-page-4",
            source_type=SourceType.LEASE,
            source_name="HUD model lease",
            locator="page 4",
            text="Tenant Rent. Rent amount: $____________________ per month.",
        ),
        Evidence(
            id="lease-page-5",
            source_type=SourceType.LEASE,
            source_name="HUD model lease",
            locator="page 5",
            text=(
                "Changes in the Tenant's Share of the Rent. The amount of rent "
                "the Tenant pays may be changed during the term."
            ),
        ),
    ]

    profile = extract_deterministic_minimum(evidence)

    assert profile.term_months == 12
    assert profile.rent is None
    assert profile.deposit is None
    assert profile.fixed_monthly_throughout_term is False
    assert profile.rent_evidence_ids == ["lease-page-4"]
    assert profile.deposit_evidence_ids == ["lease-page-2"]
    assert "rent" in profile.unknown_fields
    assert "deposit" in profile.unknown_fields


def test_deterministic_minimum_ignores_unscoped_duration() -> None:
    profile = extract_deterministic_minimum([
        Evidence(
            id="notice",
            source_type=SourceType.LEASE,
            source_name="Lease",
            locator="page 1",
            text="Records may be retained for a term of one year.",
        )
    ])
    assert profile.term_months is None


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


class TextModels:
    def __init__(self, text: str) -> None:
        self.text = text

    async def generate_content(self, **_kwargs):
        return SimpleNamespace(parsed=None, text=self.text)


class TextGeminiClient:
    def __init__(self, text: str) -> None:
        self.aio = SimpleNamespace(models=TextModels(text))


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


def test_gemini_formula_fee_becomes_unknown_instead_of_failing_profile() -> None:
    payload = {
        "rent": "2800",
        "rent_evidence_ids": ["lease-rent"],
        "fees": [
            {
                "name": "Late fee",
                "amount": "lesser of $50.00 or 5% of unpaid amount",
                "category": "one_time",
                "evidence_ids": ["lease-rent"],
            }
        ],
        "evidence_ids": ["lease-rent"],
    }
    provider = GeminiExtractionProvider(
        model="test-model",
        client=TextGeminiClient(json.dumps(payload)),
    )

    result = asyncio.run(extract_lease([evidence_item()], provider))

    assert result.rent == Decimal("2800")
    assert result.fees[0].amount is None
    assert "Late fee amount" in result.unknown_fields
    cost_profile, unknown = cost_profile_from_lease(result)
    costs = to_cost_breakdown(calculate_cost(cost_profile), unknown)
    assert costs.complete is False
    assert [fee.name for fee in costs.unknown_fees] == ["Late fee"]

