"""Independent cost eval cases; Andrew's unified runner can import run_case()."""

from __future__ import annotations

import json
from pathlib import Path

from rentguard.costs import CostLine, CostProfile, calculate_cost


CASES = Path(__file__).resolve().parent / "cases"


def run_case(path: Path) -> dict[str, object]:
    case = json.loads(path.read_text(encoding="utf-8"))
    raw = case["input"]
    profile = CostProfile(raw["term_months"], tuple(
        CostLine(
            label=item["label"],
            category=item["category"],
            amount=item["amount"],
            evidence_ids=tuple(item["evidence_ids"]),
            due_at_move_in=item["due_at_move_in"],
        ) for item in raw["lines"]
    ), fixed_monthly_throughout_term=raw.get("fixed_monthly_throughout_term"))
    result = calculate_cost(profile).as_dict()
    observed = {key: result[key] for key in case["expected"] if key != "unresolved_reasons"}
    observed["unresolved_reasons"] = [item["reason"] for item in result["unresolved_lines"]]
    return {"id": case["id"], "passed": observed == case["expected"],
            "expected": case["expected"], "observed": observed}


def main() -> int:
    paths = sorted(CASES.glob("ruochen_*.json"))
    results = [run_case(path) for path in paths]
    for item in results:
        print(f"{item['id']}: {'PASS' if item['passed'] else 'FAIL'}")
        if not item["passed"]:
            print(json.dumps({"expected": item["expected"], "observed": item["observed"]}, indent=2))
    return 0 if len(results) == 2 and all(item["passed"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
