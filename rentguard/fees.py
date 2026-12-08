"""Conservative fee applicability rules shared by arithmetic and extraction."""
import re

from .schemas import FeeApplicability


def triggered_fee_name(name: str) -> bool:
    return bool(re.search(
        r"(?i)\b(?:late (?:fee|payment)|returned (?:check|payment)|dishonou?red|"
        r"nsf|early termination|lease break|renewal fee|damage (?:fee|charge)|penalt(?:y|ies))\b",
        name,
    ))


def effective_applicability(name: str, value: FeeApplicability) -> FeeApplicability:
    # This rule can exclude a potential penalty; it never establishes that an
    # unclassified charge is required or that a tenant has incurred a penalty.
    return FeeApplicability.CONDITIONAL if triggered_fee_name(name) else FeeApplicability(value)
