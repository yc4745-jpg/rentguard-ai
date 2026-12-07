from decimal import Decimal

from rentguard.ui import _build_request, money


def test_money_formatting() -> None:
    assert money(Decimal("2925")) == "$2,925.00"
    assert money(None) == "Unknown"


def test_build_request_without_optional_context() -> None:
    request = _build_request(
        "Hidden fees", "Hidden fees", 0, "", "", "", ""
    )

    assert request.preset == "hidden-fees"
    assert request.preferences == ["Hidden fees"]
    assert request.budget is None
    assert request.address is None


def test_build_request_with_budget_and_address() -> None:
    request = _build_request(
        "Building history",
        "Heating and repairs",
        3000,
        "30-70",
        "34 Street",
        "Queens",
        "11103",
    )

    assert request.preset == "building-check"
    assert request.budget == Decimal("3000")
    assert request.address is not None
    assert request.address.zip_code == "11103"

