import asyncio

import pytest

from rentguard.fixtures import load_final_report, run_investigation
from rentguard.schemas import InvestigationRequest


def test_async_adapter_returns_requested_preset() -> None:
    report = asyncio.run(run_investigation(InvestigationRequest(preset="building-check")))
    assert report.building is not None
    assert report.building.snapshot_id == "synthetic-building-001"


def test_unknown_preset_has_readable_error() -> None:
    with pytest.raises(ValueError, match="unknown preset"):
        load_final_report("not-a-preset")

