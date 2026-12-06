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

    report = asyncio.run(
        run_investigation(request, [document], dependencies=deps)
    )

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
