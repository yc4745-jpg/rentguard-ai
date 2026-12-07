import asyncio
import json

from rentguard.fixtures import load_final_report
from rentguard.followup import (
    answer_followup,
    followup_context,
    select_followup_evidence,
)


class FakeProvider:
    def __init__(self) -> None:
        self.question = ""
        self.context = ""

    async def answer(self, *, question: str, context: str) -> str:
        self.question = question
        self.context = context
        return "Utilities are assigned to the tenant, but the amount is not stated. [lease-utilities]"


def test_followup_evidence_prefers_question_terms() -> None:
    report = load_final_report("hidden-fees")

    selected = select_followup_evidence("Who pays for utilities?", report.evidence, limit=2)

    assert selected[0].id == "lease-utilities"


def test_followup_context_is_compact_and_grounded() -> None:
    report = load_final_report("hidden-fees")

    context = json.loads(followup_context(report, "What is the facility fee?"))

    assert context["report"]["profile"]["rent"] == "2800.00"
    assert context["selected_evidence"]
    assert all("id" in item and "text" in item for item in context["selected_evidence"])


def test_answer_followup_uses_injected_provider() -> None:
    report = load_final_report("hidden-fees")
    provider = FakeProvider()

    answer = asyncio.run(answer_followup(
        "Who pays utilities?",
        report,
        history=[{"role": "user", "content": "What is the rent?"}],
        provider=provider,
    ))

    assert "lease-utilities" in answer
    assert provider.question == "Who pays utilities?"
    assert "recent_conversation" in provider.context
