import json
from pathlib import Path

from evals.live_runner import _value_at, score_report
from rentguard.schemas import FinalReport


def test_value_at_reads_nested_fields() -> None:
    assert _value_at({"a": {"b": 3}}, "a.b") == 3
    assert _value_at({"a": {}}, "a.missing") is None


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
