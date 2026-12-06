"""Fixture-backed adapter used until real modules are integrated."""

from __future__ import annotations

import asyncio
from pathlib import Path

from .schemas import FinalReport, InvestigationRequest


FIXTURE_ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "contracts"

PRESET_FIXTURES = {
    "hidden-fees": "final_report_hidden_fees.json",
    "building-check": "final_report_building_check.json",
    "evidence-conflict": "final_report_evidence_conflict.json",
}


def load_final_report(preset: str, fixture_root: Path = FIXTURE_ROOT) -> FinalReport:
    """Load and validate one synthetic report fixture."""
    try:
        filename = PRESET_FIXTURES[preset]
    except KeyError as exc:
        choices = ", ".join(sorted(PRESET_FIXTURES))
        raise ValueError(f"unknown preset {preset!r}; choose one of: {choices}") from exc
    return FinalReport.model_validate_json((fixture_root / filename).read_text())


async def run_investigation(request: InvestigationRequest) -> FinalReport:
    """Temporary adapter with the same async boundary as the future agent."""
    if request.preset is None:
        raise ValueError("the fixture-backed adapter requires a preset")
    await asyncio.sleep(0)
    return load_final_report(request.preset)

