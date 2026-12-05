"""Auditable, model-free lease cost arithmetic.

``CostProfile`` is an interim input boundary until Andrew's shared ``LeaseProfile``
schema lands. The final adapter should map extracted fields to ``CostLine`` objects;
it must not let an LLM supply computed totals. All amounts are exact ``Decimal``
values, and unresolved amounts or contradictory evidence remain explicit.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal
import re
from typing import Literal


Category = Literal["rent", "recurring_fee", "utility", "one_time_fee", "refundable_charge"]
MONTHLY = {"rent", "recurring_fee", "utility"}
_MONEY = re.compile(r"^\$?\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?$")
_CENT = Decimal("0.01")


class CostInputError(ValueError):
    """The extracted cost fields cannot be calculated safely."""


@dataclass(frozen=True)
class CostLine:
    label: str
    category: Category
    amount: Decimal | str | int | None
    evidence_ids: tuple[str, ...]
    due_at_move_in: bool | None = None


@dataclass(frozen=True)
class CostProfile:
    """Extracted charges; only verified fixed schedules support term multiplication."""

    term_months: int | None
    lines: tuple[CostLine, ...]
    # Unknown or False blocks a term total, even when one month's bill is known.
    fixed_monthly_throughout_term: bool | None = None


@dataclass(frozen=True)
class CountedLine:
    label: str
    category: Category
    amount: Decimal
    evidence_ids: tuple[str, ...]
    due_at_move_in: bool | None


@dataclass(frozen=True)
class UnresolvedLine:
    label: str
    category: Category
    reason: Literal["unknown_amount", "conflicting_amount", "conflicting_due_date"]
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class CalculatedCosts:
    known_monthly_cost: Decimal | None
    known_nonrefundable_term_cost: Decimal | None
    known_move_in_cash: Decimal | None
    monthly_is_partial: bool
    term_is_partial: bool
    move_in_is_partial: bool
    term_total_unavailable_reason: str | None
    counted_lines: tuple[CountedLine, ...]
    unresolved_lines: tuple[UnresolvedLine, ...]

    def as_dict(self) -> dict:
        """JSON-ready values; money is a string to preserve cents exactly."""
        result = asdict(self)
        for field in ("known_monthly_cost", "known_nonrefundable_term_cost", "known_move_in_cash"):
            value = result[field]
            result[field] = f"{value:.2f}" if value is not None else None
        for line in result["counted_lines"]:
            line["amount"] = f"{line['amount']:.2f}"
        return result


def _money(value: Decimal | str | int | None) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, float):
        raise CostInputError("Money must be supplied as a decimal string or integer, never a float.")
    if isinstance(value, Decimal):
        amount = value
    elif isinstance(value, int):
        amount = Decimal(value)
    elif isinstance(value, str) and _MONEY.fullmatch(value.strip()):
        amount = Decimal(value.strip().replace("$", "").replace(",", ""))
    else:
        raise CostInputError(f"Invalid money value: {value!r}.")
    if not amount.is_finite() or amount < 0 or amount != amount.quantize(_CENT):
        raise CostInputError("Money must be a nonnegative amount with at most two decimal places.")
    return amount.quantize(_CENT)


def _checked_line(line: CostLine) -> tuple[str, Category, Decimal | None, tuple[str, ...], bool | None]:
    label = " ".join(line.label.split())
    if not label:
        raise CostInputError("A cost line needs a label.")
    if line.category not in {"rent", "recurring_fee", "utility", "one_time_fee", "refundable_charge"}:
        raise CostInputError(f"Unsupported cost category: {line.category!r}.")
    if isinstance(line.evidence_ids, str):
        raise CostInputError(f"{label}: evidence_ids must be a sequence of IDs.")
    ids = tuple(dict.fromkeys(line.evidence_ids))
    if not ids or any(not isinstance(eid, str) or not eid.strip() for eid in ids):
        raise CostInputError(f"{label}: source evidence IDs are required.")
    if line.due_at_move_in is not None and not isinstance(line.due_at_move_in, bool):
        raise CostInputError(f"{label}: due_at_move_in must be true, false, or unknown.")
    return label, line.category, _money(line.amount), ids, line.due_at_move_in


def calculate_cost(profile: CostProfile) -> CalculatedCosts:
    """Calculate only quantities supported by explicit, non-conflicting evidence.

    Duplicate mentions of the same category and normalized label are counted once.
    Different stated amounts or contradictory move-in timing suppress that charge
    from totals. Unknown charges are never treated as zero. Move-in cash includes
    only charges explicitly marked as due then, so the result may be a lower bound.
    """
    term = profile.term_months
    if term is not None and (isinstance(term, bool) or not isinstance(term, int) or not 1 <= term <= 600):
        raise CostInputError("Lease term must be a positive number of months or unknown.")
    if profile.fixed_monthly_throughout_term is not None and not isinstance(profile.fixed_monthly_throughout_term, bool):
        raise CostInputError("fixed_monthly_throughout_term must be true, false, or unknown.")

    groups: dict[tuple[str, str], list[tuple[str, Category, Decimal | None, tuple[str, ...], bool | None]]] = {}
    for line in profile.lines:
        checked = _checked_line(line)
        label, category, *_ = checked
        key = (category, "base rent" if category == "rent" else label.casefold())
        groups.setdefault(key, []).append(checked)

    counted: list[CountedLine] = []
    unresolved: list[UnresolvedLine] = []
    for entries in groups.values():
        label, category = entries[0][:2]
        ids = tuple(dict.fromkeys(eid for entry in entries for eid in entry[3]))
        amounts = {entry[2] for entry in entries if entry[2] is not None}
        due_values = {entry[4] for entry in entries if entry[4] is not None}
        if len(amounts) > 1:
            unresolved.append(UnresolvedLine(label, category, "conflicting_amount", ids))
        elif len(due_values) > 1:
            unresolved.append(UnresolvedLine(label, category, "conflicting_due_date", ids))
        elif not amounts:
            unresolved.append(UnresolvedLine(label, category, "unknown_amount", ids))
        else:
            counted.append(CountedLine(label, category, next(iter(amounts)), ids,
                                       next(iter(due_values)) if due_values else None))

    rent_present = any(line.category == "rent" for line in counted)
    monthly = sum((line.amount for line in counted if line.category in MONTHLY), Decimal("0.00"))
    monthly_value = monthly if rent_present else None
    monthly_partial = not rent_present or any(line.category in MONTHLY for line in unresolved)

    one_time = sum((line.amount for line in counted if line.category == "one_time_fee"), Decimal("0.00"))
    if term is None:
        term_reason = "unknown_term"
    elif not rent_present:
        term_reason = "missing_or_conflicting_rent"
    elif profile.fixed_monthly_throughout_term is not True:
        term_reason = "monthly_schedule_not_verified"
    else:
        term_reason = None
    term_value = monthly * term + one_time if term_reason is None else None
    term_partial = term_value is None or monthly_partial or any(
        line.category == "one_time_fee" for line in unresolved
    )

    explicitly_due = [line for line in counted if line.due_at_move_in is True]
    timing_known = any(line.due_at_move_in is not None for line in counted)
    move_in_value = (sum((line.amount for line in explicitly_due), Decimal("0.00"))
                     if timing_known else None)
    move_in_partial = move_in_value is None or any(line.due_at_move_in is None for line in counted) or bool(unresolved)

    return CalculatedCosts(
        known_monthly_cost=monthly_value,
        known_nonrefundable_term_cost=term_value,
        known_move_in_cash=move_in_value,
        monthly_is_partial=monthly_partial,
        term_is_partial=term_partial,
        move_in_is_partial=move_in_partial,
        term_total_unavailable_reason=term_reason,
        counted_lines=tuple(counted),
        unresolved_lines=tuple(unresolved),
    )
