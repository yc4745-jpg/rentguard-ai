from pathlib import Path

from evals.validate_real_world import validate_manifest


def test_public_lease_manifest_hashes_and_parser_behavior() -> None:
    manifest = Path("evals/real_world_cases.json")
    result = validate_manifest(manifest)
    assert result["passed_cases"] == result["cases"] == 5

    outcomes = {item["id"]: item for item in result["results"]}
    assert outcomes["nycha_pact_sample_lease"]["evidence_pages"] == 21
    assert outcomes["arizona_scanned_residential_lease"]["observed_parser_status"] == "rejected"
