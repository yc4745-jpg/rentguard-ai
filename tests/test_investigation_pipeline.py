from __future__ import annotations

import asyncio
import json
import pytest
from decimal import Decimal
from pathlib import Path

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
    FinalReport,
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
                FeeItem(applicability="required",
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
            fees=[FeeItem(applicability="required",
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
            b"Residential lease agreement. Base rent is $2,800 and is due at move-in.\n"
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
        "check_upload",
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
    assert stages == ["parse", "check_upload", "extract", "fallback", "calculate", "partial"]


def test_contract_only_review_does_not_require_unrequested_hpd_lookup():
    deps = InvestigationDependencies(extraction_provider=EvidenceAwareExtraction(),
        embedding_provider=HashEmbeddingProvider(), investigator_model=SlowInvestigator(),
        critic_model=PassingCritic())
    report = asyncio.run(run_investigation(InvestigationRequest(), [DocumentFile("lease.txt",
        b"Residential lease agreement. Base rent is $2,800. Facility fee is $75 per month. "
        b"The tenant and landlord agree to a fixed 12-month lease term.")], dependencies=deps))
    assert report.status is ReportStatus.COMPLETE
    assert report.building.data_complete is False
    assert report.building.open_violation_count is None


def test_quick_extraction_fallback_continues_retrieval_and_agent_review():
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
            b"Residential lease agreement. Base rent is $2,800 and is due at move-in.\n"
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
    assert any(event.tool == "semantic_index" and event.status == "passed"
               for event in report.audit_events)
    assert any(event.tool == "investigate_core" and event.status == "passed"
               for event in report.audit_events)
    assert stages == ["parse", "check_upload", "extract", "fallback", "calculate",
                      "index", "investigator", "critic", "finalize", "partial"]


@pytest.mark.parametrize("bad_reference", [False, True])
def test_quick_extraction_recovers_cited_clauses_without_changing_money(bad_reference):
    from rentguard.extraction import ClauseRecovery
    from rentguard.schemas import LeaseClause

    class Recovery:
        async def extract_clauses(self, evidence):
            return ClauseRecovery(clauses=[LeaseClause(name="Entry notice",
                summary="Landlord must give notice before entry.",
                evidence_ids=["invented" if bad_reference else evidence[0].id])])

    deps = InvestigationDependencies(extraction_provider=SlowExtraction(),
        fallback_extraction_provider=EvidenceAwareExtraction(), clause_recovery_provider=Recovery(),
        embedding_provider=HashEmbeddingProvider(), investigator_model=SlowInvestigator(),
        critic_model=PassingCritic(), extraction_timeout_seconds=.01)
    report = asyncio.run(run_investigation(InvestigationRequest(), [DocumentFile("lease.txt",
        b"Residential lease agreement. Base rent is $2,800. Facility fee is $75 per month. "
        b"Tenant and landlord agree to a 12-month lease term. Landlord must give notice before entry.")],
        dependencies=deps))
    assert report.status is ReportStatus.PARTIAL
    assert report.profile.rent == Decimal("2800")
    assert bool(report.profile.clauses) is not bad_reference
    event = next(item for item in report.audit_events if item.tool == "recover_clauses")
    assert event.status == ("fallback" if bad_reference else "passed")
    assert any(item.tool == "investigate_core" and item.status == "passed" for item in report.audit_events)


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
            b"Residential lease agreement. Base rent is $2,800 and is due at move-in.\n"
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
    assert any("security deposit amount" in question for question in report.questions)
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
        [DocumentFile("lease.txt", b"Residential lease form with blank rent fields.")],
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


class NoQuestionsInvestigator:
    async def __call__(self, _instructions, _context):
        return {"findings": []}


def test_successful_agent_still_gets_missing_field_questions():
    deps = InvestigationDependencies(
        extraction_provider=UncertainExtraction(),
        embedding_provider=HashEmbeddingProvider(),
        investigator_model=NoQuestionsInvestigator(),
        critic_model=PassingCritic(),
    )
    report = asyncio.run(run_investigation(
        InvestigationRequest(),
        [DocumentFile("lease.txt", b"Renewal form with rent left blank.")],
        dependencies=deps,
    ))
    assert any("exact monthly rent" in question for question in report.questions)
    assert any("security deposit amount" in question for question in report.questions)
    assert any("Utilities" in question for question in report.questions)
    assert any(event.tool == "investigate_core" and event.status == "passed"
               for event in report.audit_events)


def test_saved_bundle_gets_questions_even_without_explicit_unknown_fields():
    from rentguard.investigation import _fallback_questions, _merge_questions

    report = FinalReport.model_validate_json(Path(
        "evals/results/fee_fix_regression_2026-12-07/hcr_three_file_bundle.json"
    ).read_text())
    report.profile.unknown_fields = []
    generated = ["Which renewal option did the landlord select?"]
    required = _fallback_questions(report.profile, report.costs, report.building)
    questions = _merge_questions(required, generated + required)
    assert any("exact monthly rent" in question for question in questions)
    assert any("initial lease term" in question for question in questions)
    assert generated[0] in questions
    assert len(questions) == len(set(questions))


class UnavailableEmbeddings:
    async def embed(self, *_args, **_kwargs):
        raise RuntimeError("private provider detail")


class SlowEmbeddings:
    async def embed(self, *_args, **_kwargs):
        await asyncio.sleep(1)


class FailingExtraction:
    async def extract(self, _evidence):
        raise RuntimeError("private extraction error")


def test_non_timeout_extraction_errors_still_return_partial_results():
    deps = InvestigationDependencies(
        extraction_provider=FailingExtraction(),
        fallback_extraction_provider=FailingExtraction(),
        embedding_provider=UnavailableEmbeddings(),
        investigator_model=NoQuestionsInvestigator(),
        critic_model=PassingCritic(),
    )
    report = asyncio.run(run_investigation(
        InvestigationRequest(), [DocumentFile("lease.txt", b"Monthly rent is $2,000.")],
        dependencies=deps,
    ))
    assert report.status is ReportStatus.PARTIAL
    assert report.questions
    assert len(report.evidence) == 1
    assert any(event.tool == "extract_lease_deterministic" for event in report.audit_events)
    assert "private extraction error" not in report.model_dump_json()


def test_critic_failure_is_identified_without_losing_lease_facts():
    from rentguard.models import ModelResponseError

    async def failed_critic(*_args):
        raise ModelResponseError("critic", "provider request failed", 503)

    deps = InvestigationDependencies(
        extraction_provider=UncertainExtraction(),
        embedding_provider=HashEmbeddingProvider(),
        investigator_model=NoQuestionsInvestigator(),
        critic_model=failed_critic,
    )
    report = asyncio.run(run_investigation(
        InvestigationRequest(), [DocumentFile("lease.txt", b"Blank lease renewal form.")],
        dependencies=deps,
    ))
    assert report.status is ReportStatus.PARTIAL
    assert report.profile.term_months == 12
    assert any("role=critic" in (event.detail or "") and "code=503" in event.detail
               for event in report.audit_events)
    assert report.questions


@pytest.mark.parametrize("provider,status", [
    (UnavailableEmbeddings(), "fallback"), (SlowEmbeddings(), "timeout"),
])
def test_index_failure_preserves_extracted_results(provider, status):
    deps = InvestigationDependencies(
        extraction_provider=UncertainExtraction(),
        embedding_provider=provider,
        investigator_model=NoQuestionsInvestigator(),
        critic_model=PassingCritic(),
        index_timeout_seconds=0.01,
    )
    report = asyncio.run(run_investigation(
        InvestigationRequest(), [DocumentFile("lease.txt", b"Rent is not specified.")],
        dependencies=deps,
    ))
    assert report.status is ReportStatus.PARTIAL
    assert report.profile.term_months == 12
    assert report.questions
    assert any(event.tool == "semantic_index" and event.status == status
               for event in report.audit_events)
    assert "private provider detail" not in report.model_dump_json()
