from decimal import Decimal
from pathlib import Path

from rentguard.documents import DocumentParseError
from rentguard.fixtures import load_final_report
from rentguard.schemas import (
    AuditEvent,
    BuildingReport,
    CostBreakdown,
    FinalReport,
    LeaseClause,
    LeaseProfile,
    MatchStatus,
    ReportStatus,
)
from rentguard.ui import (
    _build_request,
    _build_request_with_address,
    clause_review_reason,
    clause_review_unavailable,
    fee_rows,
    money,
    review_assessment,
    review_error_message,
    uploaded_document_files,
)
import pytest


def test_money_formatting() -> None:
    assert money(Decimal("2925")) == "$2,925.00"
    assert money(None) == "Unknown"


def test_uploaded_documents_treat_first_as_lease_and_rest_as_addenda() -> None:
    class Upload:
        def __init__(self, name: str, content: bytes) -> None:
            self.name = name
            self._content = content

        def getvalue(self) -> bytes:
            return self._content

    files = uploaded_document_files([
        Upload("lease.pdf", b"lease"),
        Upload("pet-addendum.pdf", b"addendum"),
    ])

    assert files[0].source_type.value == "lease"
    assert files[1].source_type.value == "addendum"


def test_build_request_without_optional_context() -> None:
    request = _build_request("Hidden fees")

    assert request.preset == "hidden-fees"
    assert "full lease" in request.preferences[0].lower()
    assert request.budget is None
    assert request.address is None


def test_build_request_maps_sample_without_extra_user_filters() -> None:
    request = _build_request("Building history")

    assert request.preset == "building-check"
    assert request.budget is None
    assert request.address is None


def test_build_request_enables_live_hpd_for_complete_address() -> None:
    request = _build_request_with_address(
        "Hidden fees",
        house_number="30-70",
        street="34 STREET",
        borough="Queens",
        zip_code="11103",
    )

    assert request.mode == "live"
    assert request.address is not None
    assert request.address.borough == "Queens"


def test_build_request_rejects_partial_hpd_address() -> None:
    with pytest.raises(ValueError, match="missing borough, ZIP code"):
        _build_request_with_address(
            "Hidden fees",
            house_number="30-70",
            street="34 STREET",
        )


def test_build_request_splits_pasted_full_street_address() -> None:
    request = _build_request_with_address(
        "Hidden fees",
        street="410 W 126TH ST",
        borough="Manhattan",
        zip_code="10027",
    )

    assert request.address is not None
    assert request.address.house_number == "410"
    assert request.address.street == "W 126TH ST"


def test_build_request_does_not_misread_numeric_street_name() -> None:
    request = _build_request_with_address(
        "Hidden fees",
        house_number="30-70",
        street="34 STREET",
        borough="Queens",
        zip_code="11103",
    )

    assert request.address is not None
    assert request.address.house_number == "30-70"
    assert request.address.street == "34 STREET"


def test_review_error_message_explains_scanned_pdf_recovery() -> None:
    message = review_error_message(
        DocumentParseError("lease.pdf: no extractable text found; scanned PDFs need OCR.")
    )

    assert "searchable PDF with selectable text" in message
    assert "Run OCR" in message


def test_review_error_message_hides_unexpected_service_details() -> None:
    message = review_error_message(RuntimeError("secret provider detail"))

    assert "secret provider detail" not in message
    assert "model service recovers" in message


def test_review_error_message_shows_actionable_address_validation() -> None:
    with pytest.raises(ValueError) as captured:
        _build_request_with_address(
            "Hidden fees",
            street="W 126TH ST",
            borough="Manhattan",
            zip_code="10027",
        )

    message = review_error_message(captured.value)

    assert "missing house number" in message
    assert "model service" not in message


def test_basic_fee_rows_preserve_unknown_amounts() -> None:
    rows = fee_rows(load_final_report("hidden-fees"))

    assert any(row["name"] == "Facility fee" and row["amount"] == "$75.00" for row in rows)
    assert any(row["name"] == "Utilities" and row["amount"] == "Unknown" for row in rows)


def test_clause_review_reason_explains_variable_cost() -> None:
    tag, reason = clause_review_reason(LeaseClause(
        name="Late fee",
        summary="The tenant may be charged the lesser of $50 or 5%.",
        evidence_ids=["lease-1"],
    ))

    assert tag == "cost concern"
    assert "additional or variable cost" in reason


def test_clause_review_reason_marks_general_fees_as_cost_concern() -> None:
    tag, _ = clause_review_reason(LeaseClause(
        name="Facility and pet fees",
        summary="Both fees recur throughout the lease.",
        evidence_ids=["lease-1"],
    ))

    assert tag == "cost concern"


def test_review_assessment_is_explainable_not_a_fairness_verdict() -> None:
    assessment = review_assessment(load_final_report("hidden-fees"))

    assert assessment["level"] == "Clarify specific terms"
    assert "unresolved amount" in assessment["summary"]


def test_clause_review_unavailable_detects_cost_only_fallback() -> None:
    report = FinalReport(
        profile=LeaseProfile(),
        costs=CostBreakdown(complete=False),
        building=BuildingReport(status=MatchStatus.UNAVAILABLE, data_complete=False),
        audit_events=[
            AuditEvent(
                tool="semantic_index",
                status="skipped",
                duration_ms=0,
                detail="quick extraction fallback",
            )
        ],
        status=ReportStatus.PARTIAL,
    )

    assert clause_review_unavailable(report) is True


@pytest.mark.parametrize("name", ["hcr_flood", "hcr_consent", "hcr_three_file_bundle"])
def test_blank_public_forms_cannot_receive_reassuring_assessment(name):
    # These reports preserve the actual previously observed model outputs.
    path = Path("evals/results/expanded_public_2026-12-07") / f"{name}.json"
    report = FinalReport.model_validate_json(path.read_text())
    assessment = review_assessment(report)
    assert assessment["level"] == "Insufficient information"
    assert "Missing:" in assessment["summary"]
    assert "before relying" in assessment["meaning"]


def test_degraded_review_is_not_a_low_risk_label():
    report = load_final_report("hidden-fees").model_copy(deep=True)
    report.audit_events.append(AuditEvent(
        tool="investigate_core", status="timeout", duration_ms=60000,
    ))
    assessment = review_assessment(report)
    assert assessment["level"] == "Review incomplete"
    assert "Retry" in assessment["meaning"]


def test_attachment_only_cannot_receive_full_assessment_even_with_known_amounts():
    report = load_final_report("hidden-fees").model_copy(deep=True)
    report.audit_events.append(AuditEvent(
        tool="check_upload", status="limited", duration_ms=0,
    ))
    assessment = review_assessment(report)
    assert assessment["level"] == "Insufficient information"
    assert "complete main lease" in assessment["summary"]


def test_nonlease_error_does_not_blame_the_model_service():
    from rentguard.upload_check import UploadContentError
    message = review_error_message(UploadContentError("Remove resume.pdf and upload your lease."))
    assert message == "Remove resume.pdf and upload your lease."
    assert "model service" not in message


@pytest.mark.parametrize("count,level", [
    (0, "No major flags found"),
    (1, "Clarify specific terms"),
    (2, "Clarify specific terms"),
])
def test_attention_labels_explain_the_next_action(count, level):
    report = FinalReport(
        profile=LeaseProfile(
            rent=Decimal("2000"), term_months=12,
            clauses=[LeaseClause(name="Late fee", summary="Additional fee applies.",
                                 evidence_ids=["lease-1"]) for _ in range(count)],
        ),
        costs=CostBreakdown(complete=True),
        building=BuildingReport(status=MatchStatus.UNAVAILABLE, data_complete=False),
        status=ReportStatus.COMPLETE,
    )
    assessment = review_assessment(report)
    assert assessment["level"] == level
    assert assessment["meaning"]
    if count == 0:
        assert "does not establish" in assessment["meaning"]

