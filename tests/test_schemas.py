from decimal import Decimal

import pytest
from pydantic import ValidationError

from rentguard.fixtures import PRESET_FIXTURES, load_final_report
from rentguard.schemas import FeeCategory, FeeItem, FinalReport


@pytest.mark.parametrize("preset", sorted(PRESET_FIXTURES))
def test_final_report_fixtures_validate(preset: str) -> None:
    report = load_final_report(preset)
    assert isinstance(report, FinalReport)
    assert report.evidence


def test_hidden_fee_totals_match_acceptance_example() -> None:
    report = load_final_report("hidden-fees")
    assert report.profile.rent == Decimal("2800.00")
    assert report.costs.known_monthly_total == Decimal("2925.00")
    assert report.costs.known_term_total == Decimal("35400.00")
    assert report.costs.known_move_in_cash == Decimal("6025.00")
    assert report.costs.complete is False


def test_contract_rejects_negative_fee() -> None:
    with pytest.raises(ValidationError):
        FeeItem(applicability="required", name="Invalid", amount=Decimal("-1"), category=FeeCategory.MONTHLY)


def test_report_rejects_unknown_evidence_link() -> None:
    report = load_final_report("hidden-fees").model_dump(mode="json")
    report["findings"][0]["evidence_ids"] = ["missing-evidence"]
    with pytest.raises(ValidationError, match="unknown evidence IDs"):
        FinalReport.model_validate(report)

