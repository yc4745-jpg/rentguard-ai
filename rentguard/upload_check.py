"""Model-free rental-document screening before any paid workflow calls.

Conservative English-language signals establish scope, not authenticity or legal
validity. Filenames and user-assigned source types do not establish relevance.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from collections.abc import Sequence

from .documents import DocumentParseError
from .schemas import Evidence


class UploadContentError(DocumentParseError):
    """Readable upload is outside scope or cannot be identified reliably."""


@dataclass(frozen=True)
class UploadCheck:
    lease_files: tuple[str, ...]
    supporting_files: tuple[str, ...]
    property_state: str | None = None
    references_attachments: bool = False

    @property
    def limited(self) -> bool:
        return not self.lease_files


_LEASE_TITLE = re.compile(
    r"\b(?:residential\s+lease|apartment\s+lease|lease\s+agreement|"
    r"rental\s+agreement|lease\s+contract|renewal\s+lease|lease\s+renewal|"
    r"model\s+lease|lease\s+for\s+(?:an?\s+)?(?:apartment|house|dwelling))\b", re.I
)
_ATTACHMENT = re.compile(
    r"\b(?:addendum|rider|disclosure|consent|notice|rent\s+receipt|rental\s+listing)\b", re.I
)
_RENTAL = re.compile(
    r"\b(?:rent|rental|lease|tenant|tenancy|landlord|lessor|lessee|"
    r"security\s+deposit|dwelling|apartment)\b", re.I
)
_TERMS = (
    r"\b(?:landlord|lessor|owner)\b.{0,200}?\b(?:tenant|lessee)\b|"
    r"\b(?:tenant|lessee)\b.{0,200}?\b(?:landlord|lessor|owner)\b",
    r"\b(?:monthly|base|annual)\s+rent\b|\brent\s+(?:is|of|amount|shall|:|\$)",
    r"\b(?:lease\s+term|term\s+of|commenc|expir|renewal|\d+[- ]month)\w*\b",
    r"\b(?:security\s+deposit|utilities|premises|tenant\s+shall|occupancy)\b",
)
_PROPERTY_STATE = re.compile(
    r"(?im)^\s*city\s*/\s*state\s*/\s*zip\s*:\s*[^\n/]{2,60}\s*/\s*([A-Z]{2})\s*/\s*\d{5}\b"
)
_ATTACHMENTS_SECTION = re.compile(r"(?im)^\s*\d{0,3}\.?\s*attachments\s*:")


def _kind(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    opening = text[:1800]
    rental_signals = set(match.group().casefold() for match in _RENTAL.finditer(text))
    title = bool(_LEASE_TITLE.search(opening))
    # Common unrelated documents can mention renting incidentally. One rental
    # word in a resume or a research paper must not turn it into a lease.
    resume = bool(re.search(r"\b(?:curriculum vitae|resume|résumé)\b", opening, re.I)) or (
        bool(re.search(r"\b(?:work|professional) experience\b", text, re.I))
        and bool(re.search(r"\b(?:education|skills)\b", text, re.I))
    )
    paper = bool(re.search(r"\babstract\b", opening, re.I)) and bool(
        re.search(r"\b(?:references|methodology|literature review)\b", text, re.I)
    )
    statement = bool(re.search(r"\b(?:credit card|bank|account) statement\b", opening, re.I))
    if paper or (not title and (resume or statement)):
        return "unrelated"
    if re.search(r"\b(?:commercial|office|vehicle|automobile|car|equipment)\s+lease\b", text[:350], re.I):
        return "unsupported"
    if not rental_signals:
        return "unidentified"
    attachment = _ATTACHMENT.search(text[:350])
    main_title = _LEASE_TITLE.search(opening)
    if attachment and (main_title is None or attachment.start() < main_title.start()):
        return "supporting"
    term_count = sum(bool(re.search(pattern, text, re.I)) for pattern in _TERMS)
    if (title and (term_count or len(rental_signals) >= 2)) or term_count >= 3:
        return "lease"
    # A listing, short excerpt, blank form, or appendix may contain only one
    # rental signal. Allow a clearly labelled limited review, never a full one.
    if title or term_count or len(rental_signals) >= 2:
        return "supporting"
    return "unidentified"


def check_upload_content(evidence: Sequence[Evidence]) -> UploadCheck:
    """Reject the entire bundle if a file is unrelated/unidentified; no silent skips."""
    groups: dict[str, list[Evidence]] = {}
    for item in evidence:
        groups.setdefault(item.id.split("-", 1)[0], []).append(item)
    leases, supporting, rejected = [], [], []
    property_states: set[str] = set()
    references_attachments = False
    for items in groups.values():
        name = items[0].source_name
        kind = _kind("\n".join(item.text for item in items))
        if kind == "lease":
            leases.append(name)
            for item in items[:2]:
                match = _PROPERTY_STATE.search(item.text)
                if match:
                    property_states.add(match.group(1).upper())
            references_attachments |= any(
                _ATTACHMENTS_SECTION.search(item.text) is not None for item in items
            )
        elif kind == "supporting":
            supporting.append(name)
        else:
            rejected.append((name, kind))
    if rejected:
        names = ", ".join(name for name, _ in rejected)
        kinds = {kind for _, kind in rejected}
        if kinds == {"unrelated"}:
            reason = "These files appear unrelated to a rental agreement."
        elif kinds == {"unsupported"}:
            reason = "RentGuard reviews residential housing documents, not commercial, vehicle, or equipment leases."
        else:
            reason = "We couldn't identify enough residential rental-document content in these files."
        raise UploadContentError(
            f"{reason} Check: {names}. Remove or replace them with a residential lease, "
            "renewal, or related addendum, then start again. No model review was started. "
            "The current content check primarily supports English documents."
        )
    property_state = next(iter(property_states)) if len(property_states) == 1 else None
    return UploadCheck(tuple(leases), tuple(supporting), property_state, references_attachments)
