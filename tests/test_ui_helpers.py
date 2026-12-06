from decimal import Decimal

from rentguard.ui import money


def test_money_formatting() -> None:
    assert money(Decimal("2925")) == "$2,925.00"
    assert money(None) == "Unknown"

