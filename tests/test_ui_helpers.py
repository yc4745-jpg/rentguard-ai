from decimal import Decimal

from rentguard.documents import DocumentParseError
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
    clause_review_unavailable,
    money,
    rank_clauses,
    review_error_message,
)


def test_money_formatting() -> None:
    assert money(Decimal("2925")) == "$2,925.00"
    assert money(None) == "Unknown"


def test_build_request_without_optional_context() -> None:
    request = _build_request(
        "Hidden fees", "Hidden fees", 0, "", "", "", ""
    )

    assert request.preset == "hidden-fees"
    assert request.preferences == ["Hidden fees"]
    assert request.budget is None
    assert request.address is None


def test_build_request_with_budget_and_address() -> None:
    request = _build_request(
        "Building history",
        "Heating and repairs",
        3000,
        "30-70",
        "34 Street",
        "Queens",
        "11103",
    )

    assert request.preset == "building-check"
    assert request.budget == Decimal("3000")
    assert request.address is not None
    assert request.address.zip_code == "11103"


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


def test_rank_clauses_prioritizes_selected_concern() -> None:
    clauses = [
        LeaseClause(name="Renewal", summary="Renews monthly", evidence_ids=["lease-1"]),
        LeaseClause(name="Late charge", summary="Adds a payment fee", evidence_ids=["lease-2"]),
    ]

    ranked = rank_clauses(clauses, "Hidden fees")

    assert ranked[0].name == "Late charge"
    assert ranked[1].name == "Renewal"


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

