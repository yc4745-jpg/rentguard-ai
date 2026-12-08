"""Auditable, model-free lease cost arithmetic and shared-output adaptation.

The extraction adapter still needs source-level payment timing and a verified fixed
schedule. The current shared LeaseProfile does not carry those facts; never infer
them from a fee name or a model-generated total.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal
import re
from typing import Literal

from .schemas import CostBreakdown, FeeCategory, FeeItem, LeaseProfile, FeeApplicability
from .fees import effective_applicability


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
    applicability: FeeApplicability = FeeApplicability.REQUIRED
    condition: str | None = None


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
    condition: str | None = None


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
    excluded_lines: tuple[CostLine, ...] = ()

    def as_dict(self) -> dict:
        """JSON-ready values; money is a string to preserve cents exactly."""
        result = asdict(self)
        for field in ("known_monthly_cost", "known_nonrefundable_term_cost", "known_move_in_cash"):
            value = result[field]
            result[field] = f"{value:.2f}" if value is not None else None
        for line in result["counted_lines"]:
            line["amount"] = f"{line['amount']:.2f}"
        for line in result["excluded_lines"]:
            line["amount"] = f"{line['amount']:.2f}" if line["amount"] is not None else None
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
    excluded: list[CostLine] = []
    conditions: dict[tuple[str, str], list[str]] = {}
    for line in profile.lines:
        checked = _checked_line(line)
        label, category, *_ = checked
        try:
            applicability = effective_applicability(label, line.applicability)
        except ValueError as exc:
            raise CostInputError("Invalid fee applicability") from exc
        if applicability != FeeApplicability.REQUIRED:
            excluded.append(CostLine(label, category, checked[2], checked[3], checked[4],
                                     applicability, line.condition))
            continue
        key = (category, "base rent" if category == "rent" else label.casefold())
        groups.setdefault(key, []).append(checked)
        if line.condition:
            conditions.setdefault(key, []).append(line.condition)

    counted: list[CountedLine] = []
    unresolved: list[UnresolvedLine] = []
    for key, entries in groups.items():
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
                                       next(iter(due_values)) if due_values else None,
                                       " · ".join(dict.fromkeys(conditions.get(key, []))) or None))

    rent_present = any(line.category == "rent" for line in counted)
    monthly = sum((line.amount for line in counted if line.category in MONTHLY), Decimal("0.00"))
    monthly_value = monthly if rent_present else None
    monthly_partial = not rent_present or any(line.category in MONTHLY for line in unresolved)

    # Applicability and payment timing are independent. Required one-time fees
    # belong to the term cost even when payable after move-in.
    one_time = sum((
        line.amount for line in counted
        if line.category == "one_time_fee"
    ), Decimal("0.00"))
    applicability_unknown = any(line.applicability == FeeApplicability.UNKNOWN for line in excluded)
    if term is None:
        term_reason = "unknown_term"
    elif not rent_present:
        term_reason = "missing_or_conflicting_rent"
    elif profile.fixed_monthly_throughout_term is not True:
        term_reason = "monthly_schedule_not_verified"
    else:
        term_reason = None
    term_value = monthly * term + one_time if term_reason is None else None
    monthly_partial = monthly_partial or applicability_unknown
    term_partial = term_value is None or monthly_partial or applicability_unknown or any(
        line.category == "one_time_fee" for line in unresolved
    )

    explicitly_due = [line for line in counted if line.due_at_move_in is True]
    all_move_in_obligations_resolved = (
        bool(counted)
        and not unresolved
        and all(line.due_at_move_in is not None for line in counted)
    )
    if explicitly_due:
        move_in_value = sum((line.amount for line in explicitly_due), Decimal("0.00"))
    elif all_move_in_obligations_resolved:
        # Every identified charge is explicitly not due at move-in.
        move_in_value = Decimal("0.00")
    else:
        # A zero lower bound is too easy to misread as "nothing is due."
        move_in_value = None
    move_in_partial = move_in_value is None or any(line.due_at_move_in is None for line in counted) or bool(unresolved) or applicability_unknown
    if move_in_value == 0 and applicability_unknown:
        move_in_value = None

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
        excluded_lines=tuple(excluded),
    )


def cost_profile_from_lease(profile: LeaseProfile) -> tuple[CostProfile, list[FeeItem]]:
    """Map structured extraction into deterministic arithmetic without guessing.

    Fees whose cadence/category is unknown stay outside arithmetic and are returned
    for the report's unknown-fee list.
    """
    lines: list[CostLine] = []
    if profile.rent_evidence_ids:
        lines.append(CostLine(
            label="Base rent",
            category="rent",
            amount=profile.rent,
            evidence_ids=tuple(profile.rent_evidence_ids),
            due_at_move_in=profile.rent_due_at_move_in,
        ))

    unknown: list[FeeItem] = []
    has_refundable_fee = False
    category_map: dict[FeeCategory, Category] = {
        FeeCategory.MONTHLY: "recurring_fee",
        FeeCategory.ONE_TIME: "one_time_fee",
        FeeCategory.REFUNDABLE: "refundable_charge",
    }
    for fee in profile.fees:
        if fee.category == FeeCategory.UNKNOWN:
            unknown.append(fee.model_copy(deep=True))
            continue
        category = category_map[fee.category]
        has_refundable_fee = has_refundable_fee or (
            category == "refundable_charge" and fee.name.casefold() in {"security deposit", "deposit"}
            and fee.amount == profile.deposit and fee.applicability == FeeApplicability.REQUIRED
        )
        if fee.evidence_ids:
            lines.append(CostLine(
                label=fee.name,
                category=category,
                amount=fee.amount,
                evidence_ids=tuple(fee.evidence_ids),
                due_at_move_in=fee.due_at_move_in,
                applicability=fee.applicability,
                condition=fee.condition,
            ))

    if profile.deposit_evidence_ids and not has_refundable_fee:
        lines.append(CostLine(
            label="Security deposit",
            category="refundable_charge",
            amount=profile.deposit,
            evidence_ids=tuple(profile.deposit_evidence_ids),
            due_at_move_in=profile.deposit_due_at_move_in,
        ))
    return CostProfile(
        term_months=profile.term_months,
        lines=tuple(lines),
        fixed_monthly_throughout_term=profile.fixed_monthly_throughout_term,
    ), unknown


def to_cost_breakdown(
    result: CalculatedCosts,
    extra_unknown: list[FeeItem] | None = None,
) -> CostBreakdown:
    """Adapt calculated values while preserving unavailable totals as null."""

    recurring: list[FeeItem] = []
    one_time: list[FeeItem] = []
    refundable: list[FeeItem] = []
    potential: list[FeeItem] = []
    unclassified: list[FeeItem] = []
    evidence_ids: list[str] = []
    for line in result.counted_lines:
        evidence_ids.extend(line.evidence_ids)
        if line.category == "rent":
            continue
        category = (FeeCategory.MONTHLY if line.category in MONTHLY else
                    FeeCategory.ONE_TIME if line.category == "one_time_fee" else
                    FeeCategory.REFUNDABLE)
        item = FeeItem(
            name=line.label,
            amount=line.amount,
            category=category,
            evidence_ids=list(line.evidence_ids),
            due_at_move_in=line.due_at_move_in,
            applicability=FeeApplicability.REQUIRED,
            condition=line.condition,
        )
        if category == FeeCategory.MONTHLY:
            recurring.append(item)
        elif category == FeeCategory.ONE_TIME:
            one_time.append(item)
        else:
            refundable.append(item)

    unknown: list[FeeItem] = []
    excluded_items = [FeeItem(
        name=line.label, amount=line.amount,
        category=(FeeCategory.MONTHLY if line.category in MONTHLY else
                  FeeCategory.ONE_TIME if line.category == "one_time_fee" else FeeCategory.REFUNDABLE),
        evidence_ids=list(line.evidence_ids), due_at_move_in=line.due_at_move_in,
        applicability=line.applicability, condition=line.condition,
    ) for line in result.excluded_lines]
    for item in [*(extra_unknown or []), *excluded_items]:
        if item.applicability in {FeeApplicability.CONDITIONAL, FeeApplicability.OPTIONAL}:
            potential.append(item.model_copy(deep=True))
        elif item.applicability == FeeApplicability.UNKNOWN:
            unclassified.append(item.model_copy(deep=True))
        else:
            unknown.append(item.model_copy(deep=True))
    has_extra_unknown = bool(unknown or unclassified)
    for item in unknown:
        evidence_ids.extend(item.evidence_ids)
    for item in potential + unclassified:
        evidence_ids.extend(item.evidence_ids)
    assumptions: list[str] = []
    for line in result.unresolved_lines:
        evidence_ids.extend(line.evidence_ids)
        unknown.append(FeeItem(name=line.label, amount=None,
                               category=FeeCategory.UNKNOWN,
                               applicability=FeeApplicability.REQUIRED,
                               evidence_ids=list(line.evidence_ids)))
        assumptions.append(f"Unresolved {line.label}: {line.reason}.")
    if result.term_total_unavailable_reason:
        assumptions.append(f"Term total unavailable: {result.term_total_unavailable_reason}.")
    if potential or unclassified:
        assumptions.append(
            "Conditional, optional and unclassified fees are listed separately and excluded "
            "from baseline costs. Potential charges are not summed: triggers and frequency may differ."
        )
    if (
        result.monthly_is_partial
        or result.term_is_partial
        or result.move_in_is_partial
        or has_extra_unknown
    ):
        assumptions.append("Displayed amounts are known subtotals, not complete obligations.")
    assumptions.append("Move-in cash includes only charges explicitly due at move-in.")

    move_in_cash = result.known_move_in_cash
    if (
        move_in_cash == Decimal("0.00")
        and has_extra_unknown
        and not any(line.due_at_move_in is True for line in result.counted_lines)
    ):
        move_in_cash = None

    return CostBreakdown(
        known_monthly_total=result.known_monthly_cost,
        known_term_total=result.known_nonrefundable_term_cost,
        known_move_in_cash=move_in_cash,
        recurring_fees=recurring,
        one_time_fees=one_time,
        refundable_fees=refundable,
        unknown_fees=unknown,
        potential_fees=potential,
        unclassified_fees=unclassified,
        complete=not (
            result.monthly_is_partial
            or result.term_is_partial
            or result.move_in_is_partial
            or has_extra_unknown
        ),
        monthly_is_partial=result.monthly_is_partial or has_extra_unknown,
        term_is_partial=result.term_is_partial or has_extra_unknown,
        move_in_is_partial=result.move_in_is_partial or has_extra_unknown,
        assumptions=assumptions,
        evidence_ids=list(dict.fromkeys(evidence_ids)),
    )
