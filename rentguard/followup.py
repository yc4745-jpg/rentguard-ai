"""Grounded follow-up answers over a completed RentGuard report."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Any, Protocol

from google import genai
from google.genai import types

from .config import Settings
from .schemas import Evidence, FinalReport


class FollowupProvider(Protocol):
    async def answer(self, *, question: str, context: str) -> str: ...


class GeminiFollowupProvider:
    """One grounded Gemini call; this is deliberately not another agent loop."""

    def __init__(self, *, model: str | None = None, client: Any | None = None) -> None:
        settings = Settings.from_env()
        self.model = model or settings.model_name
        self.client = client or genai.Client(
            enterprise=settings.google_genai_use_enterprise,
            project=settings.google_cloud_project,
            location=settings.google_cloud_location,
            http_options=types.HttpOptions(api_version="v1"),
        )

    async def answer(self, *, question: str, context: str) -> str:
        response = await self.client.aio.models.generate_content(
            model=self.model,
            contents=f"Question:\n{question}\n\nLease review context:\n{context}",
            config=types.GenerateContentConfig(
                system_instruction=(
                    "You answer a renter's follow-up question using only the supplied "
                    "RentGuard report and lease evidence. Do not invent missing terms, "
                    "amounts, legal rights, or jurisdiction-specific conclusions. "
                    "Use the supplied baseline costs; do not add conditional penalties or "
                    "unselected optional services to normal rent. Explain their triggers "
                    "and keep unknown applicability unresolved. Cite "
                    "each lease-based claim with its evidence ID in square brackets. If "
                    "the answer is not supported, say the lease review does not establish "
                    "it and suggest what to ask the landlord. Be concise, plain-language, "
                    "and explicitly distinguish information from legal advice."
                ),
                thinking_config=types.ThinkingConfig(thinking_level="LOW"),
            ),
        )
        if not response.text:
            raise RuntimeError("follow-up model returned no answer")
        return response.text.strip()


def select_followup_evidence(
    question: str,
    evidence: Sequence[Evidence],
    *,
    limit: int = 6,
) -> list[Evidence]:
    """Select relevant evidence deterministically before the grounded model call."""
    if limit < 1:
        raise ValueError("limit must be positive")
    terms = set(re.findall(r"[a-z0-9$%]+", question.casefold()))

    def score(item: Evidence) -> tuple[int, int]:
        text_terms = set(re.findall(
            r"[a-z0-9$%]+",
            f"{item.source_name} {item.locator} {item.text}".casefold(),
        ))
        return len(terms & text_terms), -len(item.text)

    ranked = sorted(enumerate(evidence), key=lambda pair: (score(pair[1]), -pair[0]), reverse=True)
    relevant = [item for _, item in ranked if score(item)[0] > 0]
    return (relevant or [item for _, item in ranked])[:limit]


def followup_context(
    report: FinalReport,
    question: str,
    history: Sequence[dict[str, str]] = (),
) -> str:
    selected = select_followup_evidence(question, report.evidence)
    compact_report = {
        "profile": report.profile.model_dump(mode="json"),
        "costs": report.costs.model_dump(mode="json"),
        "findings": [item.model_dump(mode="json") for item in report.findings],
        "questions": report.questions,
        "status": report.status.value,
    }
    evidence_block = [
        {
            "id": item.id,
            "source": item.source_name,
            "locator": item.locator,
            "text": item.text[:3500],
        }
        for item in selected
    ]
    recent_history = [
        {"role": item.get("role", ""), "content": item.get("content", "")}
        for item in history[-6:]
    ]
    return json.dumps(
        {
            "report": compact_report,
            "selected_evidence": evidence_block,
            "recent_conversation": recent_history,
        },
        default=str,
        ensure_ascii=False,
    )


async def answer_followup(
    question: str,
    report: FinalReport,
    *,
    history: Sequence[dict[str, str]] = (),
    provider: FollowupProvider | None = None,
) -> str:
    clean_question = question.strip()
    if not clean_question:
        raise ValueError("question cannot be empty")
    model = provider or GeminiFollowupProvider()
    return await model.answer(
        question=clean_question,
        context=followup_context(report, clean_question, history),
    )
