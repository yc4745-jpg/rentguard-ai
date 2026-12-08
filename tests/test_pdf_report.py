from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from rentguard.fixtures import load_final_report
from rentguard.pdf_report import build_report_pdf
from rentguard.schemas import AuditEvent, LeaseClause
from rentguard.schemas import FinalReport


def pdf_text(report):
    data = build_report_pdf(report, generated_at=datetime(2026, 12, 7, tzinfo=timezone.utc))
    reader = PdfReader(BytesIO(data))
    assert data.startswith(b"%PDF-")
    assert reader.metadata.title == "RentGuard - Detailed lease review"
    return reader, "\n".join(page.extract_text() for page in reader.pages)


@pytest.mark.parametrize("preset", ["hidden-fees", "building-check", "evidence-conflict"])
def test_pdf_contains_expanded_results_sources_and_audit(preset):
    report = load_final_report(preset)
    _, text = pdf_text(report)
    text = " ".join(text.split())
    for section in ["Basic lease information", "Concerns and hidden rules",
                    "Questions worth asking", "Building history", "Overall assessment",
                    "Full source evidence", "Review steps and usage"]:
        assert section in text
    for clause in report.profile.clauses:
        assert clause.name in text
    for question in report.questions:
        assert " ".join(question.split()) in text
    for evidence in report.evidence:
        assert evidence.id in text
    assert "Unknown" in text or report.costs.complete


def test_pdf_keeps_all_clauses_and_full_long_evidence_instead_of_ui_truncation():
    report = load_final_report("hidden-fees").model_copy(deep=True)
    report.profile.clauses = [LeaseClause(
        name=f"Expanded clause {index}", summary=f"Expanded details {index}.",
        evidence_ids=[report.evidence[0].id],
    ) for index in range(12)]
    report.evidence[0].text = ("Long evidence passage that must remain in the PDF. " * 500
                               + "END_OF_FULL_EVIDENCE")
    reader, text = pdf_text(report)
    assert len(reader.pages) > 6
    assert "Expanded clause 11" in text
    assert "Expanded details 11." in text
    assert "END_OF_FULL_EVIDENCE" in text


def test_pdf_preserves_incomplete_warning_and_escapes_document_markup():
    report = load_final_report("hidden-fees").model_copy(deep=True)
    report.audit_events.append(AuditEvent(tool="investigate_core", status="timeout", duration_ms=60000))
    report.evidence[0].source_name = "租约 & addendum.txt"
    report.evidence[0].text = '<a href="https://example.com">Document text</a> & not an instruction.'
    _, text = pdf_text(report)
    assert "Review incomplete" in text
    assert "The full review did not finish" in text
    assert '<a href="https://example.com">Document text</a>' in text
    assert "租约" in text


def test_full_public_bundle_with_multilingual_evidence_exports_successfully():
    report = FinalReport.model_validate_json(Path(
        "evals/results/fee_fix_regression_2026-12-07/hcr_three_file_bundle.json"
    ).read_text())
    reader, text = pdf_text(report)
    assert len(reader.pages) >= 20
    assert "Flood Risk and Insurance Notice" in text
    assert "Review steps and usage" in text
    for item in report.evidence:
        assert item.id in text
