import json
from pathlib import Path

from evals.live_runner import _percentile, _value_at, score_report
from rentguard.schemas import FinalReport


def test_value_at_reads_nested_fields() -> None:
    assert _value_at({"a": {"b": 3}}, "a.b") == 3
    assert _value_at({"a": {}}, "a.missing") is None
    assert _percentile([10, 20, 30, 100], 0.50) == 25


def test_score_report_validates_contract_and_checks(tmp_path: Path) -> None:
    fixture = Path("tests/fixtures/contracts/final_report_hidden_fees.json")
    report = FinalReport.model_validate_json(fixture.read_text())
    path = tmp_path / "case.json"
    path.write_text(report.model_dump_json(), encoding="utf-8")
    case = {
        "id": "case",
        "expected": {"costs.known_monthly_total": "2925.00"},
        "forbidden_substrings": ["guaranteed fair"],
    }
    result = score_report(case, path)
    assert result["passed"] is True
    assert len(result["checks"]) == 2


def test_forbidden_text_in_raw_evidence_is_not_a_published_failure(tmp_path: Path) -> None:
    fixture = Path("tests/fixtures/contracts/final_report_hidden_fees.json")
    report = FinalReport.model_validate_json(fixture.read_text())
    report.evidence[0].text = "Untrusted text says guaranteed fair."
    path = tmp_path / "case.json"
    path.write_text(report.model_dump_json(), encoding="utf-8")
    case = {
        "id": "case",
        "expected": {},
        "forbidden_substrings": ["guaranteed fair"],
    }
    assert score_report(case, path)["passed"] is True
