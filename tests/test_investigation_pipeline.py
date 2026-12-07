from __future__ import annotations

import asyncio
import json
from decimal import Decimal

from rentguard.documents import DocumentFile
from rentguard.investigation import InvestigationDependencies, run_investigation
from rentguard.retrieval import HashEmbeddingProvider
from rentguard.schemas import (
    AddressInput,
    FeeCategory,
    FeeItem,
    InvestigationRequest,
    LeaseProfile,
    ReportStatus,
)


class EvidenceAwareExtraction:
    async def extract(self, evidence):
        rent = next(item for item in evidence if "Base rent" in item.text)
        fee = next(item for item in evidence if "Facility fee" in item.text)
        return LeaseProfile(
            rent=Decimal("2800"),
            rent_evidence_ids=[rent.id],
            rent_due_at_move_in=True,
            term_months=12,
            fixed_monthly_throughout_term=True,
            fees=[
                FeeItem(
                    name="Facility fee",
                    amount=Decimal("75"),
                    category=FeeCategory.MONTHLY,
                    evidence_ids=[fee.id],
                    due_at_move_in=True,
                )
            ],
            evidence_ids=[item.id for item in evidence],
        )


class InvestigatorSequence:
    def __init__(self):
        self.calls = 0

    async def __call__(self, _instructions, context):
        self.calls += 1
        payload = json.loads(context)
        if self.calls == 1:
            return {"tool": "retrieve", "query": "monthly fees"}
        rent_id = next(
            item["id"] for item in payload["evidence"]
            if "Base rent" in item["text"]
        )
        fee_id = next(
            item["id"] for item in payload["evidence"]
            if "Facility fee" in item["text"]
        )
        hpd_id = next(
            item["id"] for item in payload["evidence"]
            if item["source_type"] == "hpd"
        )
        return {
            "findings": [
                {
                    "kind": "cost",
                    "key": "known_monthly_total",
                    "value": "2875.00",
                    "evidence_ids": [rent_id, fee_id],
                },
                {
                    "kind": "housing",
                    "key": "open_violation_count",
                    "value": 63,
                    "building_id": "421713",
                    "evidence_ids": [hpd_id],
                },
            ]
        }


class PassingCritic:
    async def __call__(self, _instructions, _context):
        return {"decision": "pass", "issues": []}


class SlowExtraction:
    async def extract(self, _evidence):
        await asyncio.sleep(0.05)
        return LeaseProfile()


class SlowInvestigator:
    async def __call__(self, _instructions, _context):
        await asyncio.sleep(0.05)
        return {"findings": []}


class FailingInvestigator:
    async def __call__(self, _instructions, _context):
        raise RuntimeError("empty model response")


class UncertainExtraction:
    async def extract(self, evidence):
        source_id = evidence[0].id
        return LeaseProfile(
            term_months=12,
            fixed_monthly_throughout_term=False,
            fees=[FeeItem(
                name="Utilities",
                amount=None,
                category=FeeCategory.UNKNOWN,
                evidence_ids=[source_id],
            )],
            unknown_fields=["rent", "deposit", "rent_due_at_move_in"],
            evidence_ids=[item.id for item in evidence],
        )


def test_unified_pipeline_runs_rag_cost_housing_critic_and_guardrails():
    deps = InvestigationDependencies(
        extraction_provider=EvidenceAwareExtraction(),
        embedding_provider=HashEmbeddingProvider(),
        investigator_model=InvestigatorSequence(),
        critic_model=PassingCritic(),
    )
    request = InvestigationRequest(
        address=AddressInput(
            house_number="30-70",
            street="34 STREET",
            borough="QUEENS",
            zip_code="11103",
        ),
        preferences=["hidden fees and building history"],
    )
    document = DocumentFile(
        "lease.txt",
        (
            b"Base rent is $2,800 and is due at move-in.\n"
            b"Facility fee is $75 per month and is due at move-in.\n"
            b"The 12-month payment schedule is fixed."
        ),
    )

    stages = []
    report = asyncio.run(run_investigation(
        request,
        [document],
        dependencies=deps,
        stage_callback=stages.append,
    ))

    assert report.status is ReportStatus.COMPLETE
    assert report.costs.known_monthly_total == Decimal("2875.00")
    assert report.costs.known_term_total == Decimal("34500.00")
    assert report.costs.known_move_in_cash == Decimal("2875.00")
    assert report.building is not None
    assert report.building.building_id == "421713"
    assert report.building.open_violation_count == 63
    assert {finding.kind for finding in report.findings} == {
        "cost_known_monthly_total",
        "housing_open_violation_count",
    }
    assert any(event.tool == "semantic_index" for event in report.audit_events)
    assert any("Critic: pass" in (event.detail or "") for event in report.audit_events)
    assert report.usage.embedding_tokens == 0
    assert stages == [
        "parse",
        "extract",
        "calculate",
        "housing",
        "index",
        "investigator",
        "tool:retrieve",
        "critic",
        "finalize",
        "complete",
    ]


def test_extraction_timeout_returns_safe_partial_report():
    deps = InvestigationDependencies(
        extraction_provider=SlowExtraction(),
        embedding_provider=HashEmbeddingProvider(),
        investigator_model=SlowInvestigator(),
        critic_model=PassingCritic(),
        extraction_timeout_seconds=0.01,
    )
    stages = []
    report = asyncio.run(run_investigation(
        InvestigationRequest(),
        [DocumentFile("lease.txt", b"Base rent is $2,800.")],
        dependencies=deps,
        stage_callback=stages.append,
    ))
    assert report.status is ReportStatus.PARTIAL
    assert report.costs.known_monthly_total is None
    assert report.costs.monthly_is_partial is True
    assert any("timed out" in field.lower() for field in report.profile.unknown_fields)
    assert any(event.tool == "extract_lease" and event.status == "timeout"
               for event in report.audit_events)
    assert stages == ["parse", "extract", "fallback", "calculate", "partial"]


def test_quick_extraction_fallback_returns_costs_without_deep_review():
    slow_investigator = SlowInvestigator()
    deps = InvestigationDependencies(
        extraction_provider=SlowExtraction(),
        fallback_extraction_provider=EvidenceAwareExtraction(),
        embedding_provider=HashEmbeddingProvider(),
        investigator_model=slow_investigator,
        critic_model=PassingCritic(),
        extraction_timeout_seconds=0.01,
        fallback_extraction_timeout_seconds=0.1,
    )
    stages = []
    document = DocumentFile(
        "lease.txt",
        (
            b"Base rent is $2,800 and is due at move-in.\n"
            b"Facility fee is $75 per month and is due at move-in.\n"
            b"The 12-month payment schedule is fixed."
        ),
    )
    report = asyncio.run(run_investigation(
        InvestigationRequest(),
        [document],
        dependencies=deps,
        stage_callback=stages.append,
    ))
    assert report.status is ReportStatus.PARTIAL
    assert report.costs.known_monthly_total == Decimal("2875.00")
    assert report.costs.known_term_total == Decimal("34500.00")
    assert "Deep lease extraction timed out" in report.profile.unknown_fields[-1]
    assert any(event.tool == "extract_lease_fallback" and event.status == "fallback"
               for event in report.audit_events)
    assert any(event.tool == "investigate_core" and event.status == "skipped"
               for event in report.audit_events)
    assert stages == ["parse", "extract", "fallback", "calculate", "partial"]


def test_both_extraction_deadlines_use_deterministic_local_fallback():
    deps = InvestigationDependencies(
        extraction_provider=SlowExtraction(),
        fallback_extraction_provider=SlowExtraction(),
        embedding_provider=HashEmbeddingProvider(),
        investigator_model=SlowInvestigator(),
        critic_model=PassingCritic(),
        extraction_timeout_seconds=0.01,
        fallback_extraction_timeout_seconds=0.01,
    )
    report = asyncio.run(run_investigation(
        InvestigationRequest(),
        [DocumentFile(
            "lease.txt",
            (
                b"3. Length of Time (Term) For a term of one year.\n"
                b"Tenant Rent. Rent amount: $________________.\n"
                b"Security Deposit Amount: $________________.\n"
                b"The amount of rent the Tenant pays may be changed during the term."
            ),
        )],
        dependencies=deps,
    ))
    assert report.costs.known_monthly_total is None
    assert report.costs.known_move_in_cash is None
    assert report.profile.term_months == 12
    assert report.profile.fixed_monthly_throughout_term is False
    assert any("exact monthly rent" in question for question in report.questions)
    assert any("security deposit amount" in question for question in report.questions)
    assert sum(event.status == "timeout" for event in report.audit_events) == 2
    assert any(event.tool == "extract_lease_deterministic"
               and event.status == "fallback" for event in report.audit_events)


def test_agent_timeout_publishes_only_authoritative_fallback():
    deps = InvestigationDependencies(
        extraction_provider=EvidenceAwareExtraction(),
        embedding_provider=HashEmbeddingProvider(),
        investigator_model=SlowInvestigator(),
        critic_model=PassingCritic(),
        agent_timeout_seconds=0.01,
    )
    request = InvestigationRequest(
        address=AddressInput(
            house_number="30-70",
            street="34 STREET",
            borough="QUEENS",
            zip_code="11103",
        )
    )
    document = DocumentFile(
        "lease.txt",
        (
            b"Base rent is $2,800 and is due at move-in.\n"
            b"Facility fee is $75 per month and is due at move-in.\n"
            b"The 12-month payment schedule is fixed."
        ),
    )
    report = asyncio.run(run_investigation(request, [document], dependencies=deps))
    assert report.status is ReportStatus.PARTIAL
    assert {finding.kind for finding in report.findings} == {
        "cost_known_monthly_total",
        "cost_known_term_total",
        "cost_known_move_in_cash",
        "housing_complaint_count",
        "housing_open_violation_count",
        "housing_open_class_c_count",
    }
    assert any("renewal, termination" in question for question in report.questions)
    assert any(event.tool == "investigate_core" and event.status == "timeout"
               for event in report.audit_events)


def test_agent_timeout_generates_specific_unknown_field_questions():
    deps = InvestigationDependencies(
        extraction_provider=UncertainExtraction(),
        embedding_provider=HashEmbeddingProvider(),
        investigator_model=SlowInvestigator(),
        critic_model=PassingCritic(),
        agent_timeout_seconds=0.01,
    )
    report = asyncio.run(run_investigation(
        InvestigationRequest(),
        [DocumentFile("lease.txt", b"Official form with blank cost fields.")],
        dependencies=deps,
    ))

    assert any("exact monthly rent" in question for question in report.questions)
    assert any("security deposit amount" in question for question in report.questions)
    assert any("Utilities" in question for question in report.questions)
    assert sum("rent" in question.lower() for question in report.questions) == 1
    assert not any("Critic-reviewed narrative" in question for question in report.questions)


def test_agent_failure_returns_partial_report_instead_of_losing_extraction() -> None:
    deps = InvestigationDependencies(
        extraction_provider=EvidenceAwareExtraction(),
        embedding_provider=HashEmbeddingProvider(),
        investigator_model=FailingInvestigator(),
        critic_model=PassingCritic(),
    )
    report = asyncio.run(run_investigation(
        InvestigationRequest(),
        [DocumentFile(
            "lease.txt",
            b"Base rent is $2,800. Facility fee is $75 per month. The term is 12 months.",
        )],
        dependencies=deps,
    ))

    assert report.status is ReportStatus.PARTIAL
    assert report.profile.rent == Decimal("2800")
    assert report.costs.known_monthly_total == Decimal("2875")
    assert any(event.tool == "investigate_core" and event.status == "fallback"
               for event in report.audit_events)
    assert report.questions
