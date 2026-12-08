from decimal import Decimal
from io import BytesIO

from pypdf import PdfReader

from rentguard.costs import CostLine, CostProfile, calculate_cost, cost_profile_from_lease, to_cost_breakdown
from rentguard.fixtures import load_final_report
from rentguard.pdf_report import build_report_pdf
from rentguard.report_view import fee_rows
from rentguard.schemas import FeeItem, LeaseProfile


def test_required_later_charge_counts_but_penalties_and_unselected_services_do_not():
    result = calculate_cost(CostProfile(12, (
        CostLine("Rent", "rent", "2725", ("p1",), True),
        CostLine("Amenities", "recurring_fee", "75", ("p1",), True),
        CostLine("Required inspection", "one_time_fee", "100", ("p1",), False,
                 condition="Due in month two"),
        CostLine("Security deposit", "refundable_charge", "2725", ("p1",), True),
        # Even an incorrectly marked late charge must not enter baseline costs.
        CostLine("Late fee", "one_time_fee", "50", ("p1",), False),
        CostLine("Parking", "recurring_fee", "40", ("p1",), False, "optional", "If selected"),
        CostLine("Pet charge", "recurring_fee", "25", ("p1",), False, "conditional", "If keeping a pet"),
    ), True))
    costs = to_cost_breakdown(result)
    assert costs.known_monthly_total == Decimal("2800")
    assert costs.known_term_total == Decimal("33700")
    assert costs.known_move_in_cash == Decimal("5525")
    assert costs.complete
    assert {fee.name for fee in costs.potential_fees} == {"Late fee", "Parking", "Pet charge"}
    assert costs.one_time_fees[0].condition == "Due in month two"


def test_unspecified_applicability_is_not_assumed_mandatory_or_zero():
    profile = LeaseProfile(rent="2000", rent_evidence_ids=["p1"], term_months=12,
        fixed_monthly_throughout_term=True, rent_due_at_move_in=True,
        fees=[FeeItem(name="Service", amount="50", category="monthly", evidence_ids=["p1"])])
    raw, unknown = cost_profile_from_lease(profile)
    costs = to_cost_breakdown(calculate_cost(raw), unknown)
    assert costs.known_monthly_total == Decimal("2000")
    assert costs.unclassified_fees[0].name == "Service"
    assert costs.monthly_is_partial and not costs.complete


def test_refundable_pet_deposit_does_not_hide_security_deposit():
    profile = LeaseProfile(deposit="2000", deposit_evidence_ids=["p1"], deposit_due_at_move_in=True,
        fees=[FeeItem(name="Pet deposit", amount="200", category="refundable",
                      applicability="required", due_at_move_in=True, evidence_ids=["p2"])])
    raw, unknown = cost_profile_from_lease(profile)
    costs = to_cost_breakdown(calculate_cost(raw), unknown)
    assert costs.known_move_in_cash == Decimal("2200")
    assert len(costs.refundable_fees) == 2


def test_pdf_and_json_preserve_fee_groups_and_trigger_formula():
    report = load_final_report("hidden-fees").model_copy(deep=True)
    report.profile.fees.append(FeeItem(name="Late payment fee", amount=None, category="one_time",
        applicability="conditional", condition="After five days, the lesser of $50 or 5% of rent.",
        evidence_ids=[report.evidence[0].id]))
    raw, unknown = cost_profile_from_lease(report.profile)
    report.costs = to_cost_breakdown(calculate_cost(raw), unknown)
    rows = fee_rows(report)
    assert rows[-1]["group"] == "Possible charges and penalties"
    assert report.model_dump(mode="json")["costs"]["potential_fees"][0]["amount"] is None
    data = build_report_pdf(report)
    text = " ".join(page.extract_text() for page in PdfReader(BytesIO(data)).pages)
    assert "Possible charges and penalties" in text
    assert "the lesser of $50 or 5% of rent" in text


def test_included_utilities_are_informational_not_an_extra_cost_warning():
    from rentguard.report_view import clause_review_reason
    from rentguard.schemas import LeaseClause
    assert clause_review_reason(LeaseClause(name="Utilities included",
        summary="Water, electricity and gas are included in base rent."))[0] == "important term"
    assert clause_review_reason(LeaseClause(name="Water",
        summary="Water is not included in rent."))[0] == "cost concern"
