"""Validate frozen public lease files, provenance hashes, and parser expectations."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from rentguard.documents import DocumentParseError, parse_documents


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = Path(__file__).with_name("real_world_cases.json")


def validate_case(case: dict[str, Any]) -> dict[str, Any]:
    path = ROOT / case["file"]
    content = path.read_bytes()
    observed_hash = sha256(content).hexdigest()
    hash_passed = observed_hash == case["source"]["sha256"]
    expected = case["expected_parser"]

    try:
        evidence = parse_documents([path])
    except DocumentParseError as exc:
        observed_status = "rejected"
        detail = str(exc)
        parser_passed = (
            expected["status"] == "rejected"
            and expected["error_substring"] in detail
        )
        evidence_pages = 0
    else:
        observed_status = "passed"
        detail = f"{len(evidence)} evidence pages"
        evidence_pages = len(evidence)
        parser_passed = (
            expected["status"] == "passed"
            and evidence_pages == expected["evidence_pages"]
        )

    return {
        "id": case["id"],
        "passed": hash_passed and parser_passed,
        "hash_passed": hash_passed,
        "parser_passed": parser_passed,
        "expected_parser_status": expected["status"],
        "observed_parser_status": observed_status,
        "evidence_pages": evidence_pages,
        "detail": detail,
    }


def validate_manifest(path: Path) -> dict[str, Any]:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    results = [validate_case(case) for case in manifest["cases"]]
    return {
        "suite": manifest["suite"],
        "frozen_at": manifest["frozen_at"],
        "cases": len(results),
        "passed_cases": sum(result["passed"] for result in results),
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args()
    result = validate_manifest(args.manifest)
    print(json.dumps(result, indent=2))
    return 0 if result["cases"] == result["passed_cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
