from pathlib import Path

from evals.validate_real_world import validate_manifest
from rentguard.costs import calculate_cost, cost_profile_from_lease, to_cost_breakdown
from rentguard.schemas import FinalReport


def test_public_lease_manifest_hashes_and_parser_behavior() -> None:
    manifest = Path("evals/real_world_cases.json")
    result = validate_manifest(manifest)
    assert result["passed_cases"] == result["cases"] == 5

    outcomes = {item["id"]: item for item in result["results"]}
    assert outcomes["nycha_pact_sample_lease"]["evidence_pages"] == 21
    assert outcomes["arizona_scanned_residential_lease"]["observed_parser_status"] == "rejected"


def test_public_hud_profile_no_longer_renders_ambiguous_zero_move_in() -> None:
    saved = Path(
        "evals/results/public_form_2026-12-06/hud_subsidized_model_lease.json"
    )
    report = FinalReport.model_validate_json(saved.read_text(encoding="utf-8"))
    cost_profile, unknown = cost_profile_from_lease(report.profile)
    recalculated = to_cost_breakdown(calculate_cost(cost_profile), unknown)

    assert report.costs.known_move_in_cash == 0
    assert recalculated.known_move_in_cash is None
    assert recalculated.move_in_is_partial is True
