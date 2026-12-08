"""Shared report wording for the screen and downloadable PDF."""

from decimal import Decimal
import re

from .schemas import FinalReport, LeaseClause, FeeApplicability, FeeCategory
from .fees import effective_applicability


def money(value: Decimal | None) -> str:
    return "Unknown" if value is None else f"${value:,.2f}"


def clause_review_unavailable(report: FinalReport) -> bool:
    if report.profile.clauses and any(
        event.tool == "recover_clauses" and event.status == "passed"
        for event in report.audit_events
    ):
        return False
    return any(
        (event.tool == "semantic_index" and event.status == "skipped")
        or (event.tool == "extract_lease" and event.status in {"timeout", "fallback"})
        for event in report.audit_events
    )


def lease_term(value: int | None) -> str:
    if value is None:
        return "Unknown"
    return f"{value} month{'s' if value != 1 else ''}"


def fee_rows(report: FinalReport) -> list[dict[str, str]]:
    """Return display rows without converting unknown amounts into zero."""
    rows: list[dict[str, str]] = []
    for fee in report.profile.fees:
        if (
            fee.name.casefold() in {"rent", "base rent", "monthly rent"}
            and fee.amount == report.profile.rent
        ):
            continue
        timing = fee.category.value.replace("_", " ").title()
        if fee.due_at_move_in is True:
            timing += " · due at move-in"
        applicability = effective_applicability(fee.name, fee.applicability)
        if applicability == FeeApplicability.REQUIRED:
            group = "Refundable deposits" if fee.category == FeeCategory.REFUNDABLE else "Required charges"
            status = "Confirmed obligation" if fee.amount is not None else "Required; amount unclear"
        elif applicability in {FeeApplicability.CONDITIONAL, FeeApplicability.OPTIONAL}:
            group = "Possible charges and penalties"
            status = "Optional service" if applicability == FeeApplicability.OPTIONAL else "Only if triggered"
        else:
            group, status = "Applicability to confirm", "Not established as required"
        rows.append({
            "name": fee.name,
            "amount": money(fee.amount),
            "timing": timing,
            "status": status,
            "group": group,
            "condition": fee.condition or ("Confirm the trigger or selection in the cited lease." if applicability != FeeApplicability.REQUIRED else ""),
        })
    return rows


def clause_review_reason(clause: LeaseClause) -> tuple[str, str]:
    text = f"{clause.name} {clause.summary}".casefold()
    if (any(word in text for word in ("utility", "utilities", "electric", "gas", "water"))
            and "included" in text and not re.search(r"\b(?:not|aren't|isn't)\s+included\b", text)):
        return "important term", "Specifies utilities included in rent; confirm the scope against the cited lease."
    if any(word in text for word in ("waiver", "indemn", "liability", "not liable")):
        return "review closely", "May shift responsibility or limit remedies available to the tenant."
    if any(word in text for word in ("automatic renewal", "auto-renew", "termination", "terminate")):
        return "review closely", "May affect how the lease renews or how the renter can leave."
    if re.search(r"\bfees?\b", text) or any(word in text for word in ("penalty", "charge")):
        return "cost concern", "May create an additional or variable cost beyond the headline rent."
    if any(word in text for word in ("entry", "access", "inspection")):
        return "review closely", "May affect notice and privacy expectations during the tenancy."
    if any(word in text for word in ("repair", "maintenance", "damage", "habitability", "heat")):
        return "responsibility", "May affect who must arrange or pay for repairs and essential services."
    if any(word in text for word in ("utility", "electric", "gas", "water", "amenity")):
        return "cost concern", "May add a cost whose amount or billing method needs confirmation."
    return "important term", "Material lease language worth confirming before signing."


ASSESSMENT_GUIDE = {
    "Insufficient information": "The rent or lease term is missing. Upload the completed lease and relevant addenda before relying on an overall assessment.",
    "Review incomplete": "Extraction, retrieval, or the independent agent review did not finish. Available facts are shown, but some terms may not have been checked. Retry the review.",
    "Resolve key issues": "Conflicting information needs resolution. Ask the landlord which stated terms control and obtain written clarification before signing.",
    "Clarify specific terms": "Some charges or clauses need confirmation. Read the highlighted terms and use the suggested questions to clarify them.",
    "No major flags found": "No major flags were identified in the extracted information. This does not establish that the lease is fair, lawful, or free of hidden risks.",
}


def review_assessment(report: FinalReport) -> dict[str, str]:
    """Explain coverage before attention; never equate missing evidence with safety."""
    unknown_count = len(report.costs.unknown_fees)
    unclassified_count = len(report.costs.unclassified_fees)
    conflict_count = len(report.profile.conflicts)
    close_review_count = sum(
        clause_review_reason(clause)[0] in {"review closely", "cost concern"}
        for clause in report.profile.clauses
    )
    missing = []
    supporting_only = any(
        event.tool == "check_upload" and event.status == "limited"
        for event in report.audit_events
    )
    if report.profile.rent is None:
        missing.append("monthly rent")
    if report.profile.term_months is None:
        missing.append("lease term")
    degraded = clause_review_unavailable(report) or any(
        event.tool in {"investigate_core", "semantic_index", "extract_lease"}
        and event.status in {"timeout", "fallback", "skipped"}
        for event in report.audit_events
    )
    extraction_failed = any(
        event.tool == "extract_lease" and event.status in {"timeout", "fallback"}
        for event in report.audit_events
    )
    if supporting_only:
        level, tone = "Insufficient information", "incomplete"
    elif extraction_failed:
        level, tone = "Review incomplete", "incomplete"
    elif missing:
        level, tone = "Insufficient information", "incomplete"
    elif degraded:
        level, tone = "Review incomplete", "incomplete"
    elif conflict_count:
        level, tone = "Resolve key issues", "high"
    elif unknown_count or unclassified_count or close_review_count or not report.costs.complete:
        level, tone = "Clarify specific terms", "moderate"
    else:
        level, tone = "No major flags found", "lower"

    parts = []
    if supporting_only:
        parts.append("Only supporting documents or excerpts were identified; the complete main lease is needed.")
    if missing:
        prefix = "Not extracted: " if extraction_failed else "Missing: "
        parts.append(prefix + " and ".join(missing) + ".")
    if degraded:
        parts.append("The full review did not finish; some concerns may not have been identified.")
    if unknown_count:
        parts.append(f"{unknown_count} charge(s) have an unresolved amount.")
    if unclassified_count:
        parts.append(f"Whether {unclassified_count} charge(s) apply to this tenant needs confirmation.")
    if report.costs.potential_fees:
        parts.append("Potential charges are listed separately; no penalty or optional purchase is assumed.")
    if conflict_count:
        parts.append(f"{conflict_count} field(s) contain conflicting information.")
    if close_review_count:
        parts.append(f"{close_review_count} clause(s) deserve closer attention; see Concerns.")
    if not report.costs.complete:
        parts.append("The full cost has not been established; unknown amounts are not zero.")
    if not parts:
        parts.append("No major flags were identified in the extracted fields.")
    return {"level": level, "tone": tone, "summary": " ".join(parts),
            "meaning": ASSESSMENT_GUIDE[level]}

