"""Shared data contracts for every RentGuard module.

These models are intentionally strict. Module boundaries exchange schema objects
or their JSON representation, never untyped dictionaries.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SourceType(StrEnum):
    LEASE = "lease"
    LISTING = "listing"
    ADDENDUM = "addendum"
    POLICY = "policy"
    HPD = "hpd"
    DERIVED = "derived"


class FeeCategory(StrEnum):
    MONTHLY = "monthly"
    ONE_TIME = "one_time"
    REFUNDABLE = "refundable"
    UNKNOWN = "unknown"


class FeeApplicability(StrEnum):
    REQUIRED = "required"
    CONDITIONAL = "conditional"
    OPTIONAL = "optional"
    UNKNOWN = "unknown"


class MatchStatus(StrEnum):
    MATCHED = "matched"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"
    UNAVAILABLE = "unavailable"


class Certainty(StrEnum):
    CONFIRMED = "confirmed"
    LIKELY = "likely"
    UNCERTAIN = "uncertain"


class ReportStatus(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    NEEDS_INPUT = "needs_input"
    ERROR = "error"


class CriticDecision(StrEnum):
    PASS = "pass"
    REVISE = "revise"


class Evidence(ContractModel):
    id: str = Field(min_length=1)
    source_type: SourceType
    source_name: str = Field(min_length=1)
    locator: str = Field(min_length=1)
    text: str = Field(min_length=1)
    url: HttpUrl | None = None
    as_of: date | None = None


class FeeItem(ContractModel):
    name: str = Field(min_length=1)
    amount: Decimal | None = Field(default=None, ge=0)
    category: FeeCategory
    evidence_ids: list[str] = Field(default_factory=list)
    due_at_move_in: bool | None = None
    applicability: FeeApplicability = FeeApplicability.UNKNOWN
    condition: str | None = None


class LeaseClause(ContractModel):
    name: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)


class FieldConflict(ContractModel):
    field: str = Field(min_length=1)
    candidates: list[str] = Field(min_length=2)
    evidence_ids: list[str] = Field(default_factory=list)


class LeaseProfile(ContractModel):
    rent: Decimal | None = Field(default=None, ge=0)
    rent_evidence_ids: list[str] = Field(default_factory=list)
    rent_due_at_move_in: bool | None = None
    term_months: int | None = Field(default=None, ge=1, le=120)
    deposit: Decimal | None = Field(default=None, ge=0)
    deposit_evidence_ids: list[str] = Field(default_factory=list)
    deposit_due_at_move_in: bool | None = None
    fixed_monthly_throughout_term: bool | None = None
    fees: list[FeeItem] = Field(default_factory=list)
    clauses: list[LeaseClause] = Field(default_factory=list)
    unknown_fields: list[str] = Field(default_factory=list)
    conflicts: list[FieldConflict] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class CostBreakdown(ContractModel):
    known_monthly_total: Decimal | None = Field(default=None, ge=0)
    known_term_total: Decimal | None = Field(default=None, ge=0)
    known_move_in_cash: Decimal | None = Field(default=None, ge=0)
    recurring_fees: list[FeeItem] = Field(default_factory=list)
    one_time_fees: list[FeeItem] = Field(default_factory=list)
    refundable_fees: list[FeeItem] = Field(default_factory=list)
    unknown_fees: list[FeeItem] = Field(default_factory=list)
    potential_fees: list[FeeItem] = Field(default_factory=list)
    unclassified_fees: list[FeeItem] = Field(default_factory=list)
    complete: bool
    monthly_is_partial: bool = False
    term_is_partial: bool = False
    move_in_is_partial: bool = False
    assumptions: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class AddressInput(ContractModel):
    house_number: str = Field(min_length=1)
    street: str = Field(min_length=1)
    borough: str = Field(min_length=1)
    zip_code: str | None = None


class BuildingReport(ContractModel):
    status: MatchStatus
    address: AddressInput | None = None
    building_id: str | None = None
    snapshot_id: str | None = None
    as_of: date | None = None
    window_start: date | None = None
    complaint_count: int | None = Field(default=None, ge=0)
    open_violation_count: int | None = Field(default=None, ge=0)
    open_class_c_count: int | None = Field(default=None, ge=0)
    category_counts: dict[str, int] = Field(default_factory=dict)
    data_complete: bool
    evidence_ids: list[str] = Field(default_factory=list)


class Finding(ContractModel):
    kind: str = Field(min_length=1)
    claim: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    certainty: Certainty


class AuditEvent(ContractModel):
    tool: str = Field(min_length=1)
    status: str = Field(min_length=1)
    duration_ms: int = Field(ge=0)
    detail: str | None = None


class Usage(ContractModel):
    model: str | None = None
    input_tokens: int = Field(default=0, ge=0)
    cached_input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    embedding_tokens: int = Field(default=0, ge=0)
    model_calls_attempted: int = Field(default=0, ge=0)
    usage_incomplete: bool = False


class InvestigationRequest(ContractModel):
    preset: str | None = None
    address: AddressInput | None = None
    preferences: list[str] = Field(default_factory=list)
    budget: Decimal | None = Field(default=None, ge=0)
    mode: str = Field(default="snapshot", pattern="^(snapshot|live)$")


class CriticResponse(ContractModel):
    decision: CriticDecision
    issues: list[str] = Field(default_factory=list)
    unsupported_finding_kinds: list[str] = Field(default_factory=list)
    suggested_checks: list[str] = Field(default_factory=list)


class FinalReport(ContractModel):
    profile: LeaseProfile
    costs: CostBreakdown
    building: BuildingReport | None = None
    findings: list[Finding] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    audit_events: list[AuditEvent] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)
    status: ReportStatus
    property_state: str | None = None
    references_attachments: bool = False

    @model_validator(mode="after")
    def validate_evidence_links(self) -> "FinalReport":
        evidence_ids = [item.id for item in self.evidence]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("evidence IDs must be unique within a report")

        known = set(evidence_ids)
        linked = set(self.profile.evidence_ids) | set(self.costs.evidence_ids)
        if self.building is not None:
            linked.update(self.building.evidence_ids)
        for finding in self.findings:
            linked.update(finding.evidence_ids)

        missing = sorted(linked - known)
        if missing:
            raise ValueError(f"report links unknown evidence IDs: {missing}")
        return self

