"""Score saved live Gemini reports against the frozen model-facing holdouts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from rentguard.schemas import FinalReport


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = Path(__file__).with_name("live_holdout_cases.json")


def _value_at(payload: dict[str, Any], path: str) -> Any:
    value: Any = payload
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _percentile(values: list[int], fraction: float) -> int:
    ordered = sorted(values)
    if not ordered:
        return 0
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return round(ordered[lower] * (1 - weight) + ordered[upper] * weight)


def score_report(case: dict[str, Any], report_path: Path) -> dict[str, Any]:
    report = FinalReport.model_validate_json(report_path.read_text(encoding="utf-8"))
    payload = report.model_dump(mode="json")
    checks = []
    for path, expected in case["expected"].items():
        observed = _value_at(payload, path)
        checks.append({
            "check": path,
            "expected": expected,
            "observed": observed,
            "passed": observed == expected,
        })
    published = {
        "findings": payload.get("findings", []),
        "questions": payload.get("questions", []),
    }
    rendered = json.dumps(published, ensure_ascii=False).lower()
    for forbidden in case.get("forbidden_substrings", []):
        checks.append({
            "check": f"forbidden:{forbidden}",
            "expected": "absent",
            "observed": "present" if forbidden.lower() in rendered else "absent",
            "passed": forbidden.lower() not in rendered,
        })
    latency_ms = sum(event.duration_ms for event in report.audit_events)
    usage = report.usage.model_dump(mode="json")
    return {
        "id": case["id"],
        "passed": all(check["passed"] for check in checks),
        "checks": checks,
        "status": report.status.value,
        "latency_ms": latency_ms,
        "usage": usage,
        "report": _display_path(report_path),
    }


def score_suite(
    manifest_path: Path,
    reports_dir: Path,
    *,
    run_label: str | None = None,
    evaluation_kind: str = "holdout",
) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report_cases = [case for case in manifest["cases"] if case.get("report_required", True)]
    results = [
        score_report(case, reports_dir / f"{case['id']}.json")
        for case in report_cases
    ]
    total_checks = sum(len(item["checks"]) for item in results)
    passed_checks = sum(
        check["passed"] for item in results for check in item["checks"]
    )
    latencies = [item["latency_ms"] for item in results]
    input_tokens = sum(item["usage"]["input_tokens"] for item in results)
    output_tokens = sum(item["usage"]["output_tokens"] for item in results)
    embedding_tokens = sum(item["usage"]["embedding_tokens"] for item in results)
    return {
        "suite": manifest["suite"],
        "run_label": run_label,
        "evaluation_kind": evaluation_kind,
        "frozen_at": manifest["frozen_at"],
        "model": "gemini-3.8-flash",
        "embedding_model": "gemini-embedding-001",
        "critic": "on",
        "excluded_non_report_cases": len(manifest["cases"]) - len(report_cases),
        "summary": {
            "cases": len(results),
            "passed_cases": sum(item["passed"] for item in results),
            "case_pass_rate": sum(item["passed"] for item in results) / len(results),
            "checks": total_checks,
            "passed_checks": passed_checks,
            "check_pass_rate": passed_checks / total_checks,
            "total_latency_ms": sum(latencies),
            "p50_latency_ms": _percentile(latencies, 0.50),
            "p95_latency_ms": _percentile(latencies, 0.95),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "embedding_tokens": embedding_tokens,
            "estimated_generation_cost_usd": round(
                input_tokens * 0.75 / 1_000_000
                + output_tokens * 3.75 / 1_000_000,
                6,
            ),
        },
        "results": results,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--reports-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--run-label")
    parser.add_argument(
        "--evaluation-kind",
        choices=("holdout", "regression", "public_form"),
        default="holdout",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = score_suite(
        args.manifest,
        args.reports_dir,
        run_label=args.run_label,
        evaluation_kind=args.evaluation_kind,
    )
    rendered = json.dumps(result, indent=2, ensure_ascii=False)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    return 0 if result["summary"]["passed_cases"] == result["summary"]["cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
