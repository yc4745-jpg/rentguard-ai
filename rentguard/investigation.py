"""Unified RentGuard investigation workflow."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from time import perf_counter
from typing import Any, Iterable

from .agent import investigate_core
from .costs import (
    CalculatedCosts,
    calculate_cost,
    cost_profile_from_lease,
    to_cost_breakdown,
)
from .documents import DocumentFile, parse_documents
from .extraction import ExtractionProvider, GeminiExtractionProvider, extract_lease
from .housing import ROOT as HPD_ROOT
from .housing import load_building_report, resolve_preset_address
from .models import GeminiJsonModel
from .retrieval import (
    EmbeddingProvider,
    GeminiEmbeddingProvider,
    SemanticIndex,
    chunk_evidence,
    retrieve,
)
from .schemas import (
    AuditEvent,
    BuildingReport,
    Certainty,
    Evidence,
    FinalReport,
    Finding,
    InvestigationRequest,
    MatchStatus,
    ReportStatus,
    Usage,
)


@dataclass(slots=True)
class InvestigationDependencies:
    extraction_provider: ExtractionProvider
    embedding_provider: EmbeddingProvider
    investigator_model: Any
    critic_model: Any
    snapshot_root: Path = HPD_ROOT


def production_dependencies() -> InvestigationDependencies:
    return InvestigationDependencies(
        extraction_provider=GeminiExtractionProvider(),
        embedding_provider=GeminiEmbeddingProvider(),
        investigator_model=GeminiJsonModel(role="investigator"),
        critic_model=GeminiJsonModel(role="critic"),
    )


async def run_investigation(
    request: InvestigationRequest,
    files: Iterable[DocumentFile | Path | Any],
    *,
    dependencies: InvestigationDependencies | None = None,
    use_critic: bool = True,
    max_tools: int = 4,
) -> FinalReport:
    """Run parsing, extraction, arithmetic, retrieval, HPD, review, and gating."""
    if request.mode != "snapshot":
        raise ValueError("the MVP supports snapshot mode only")
    deps = dependencies or production_dependencies()
    audit: list[AuditEvent] = []

    started = perf_counter()
    document_evidence = parse_documents(files)
    audit.append(_event("parse_documents", started, f"{len(document_evidence)} evidence items"))

    started = perf_counter()
    profile = await extract_lease(document_evidence, deps.extraction_provider)
    audit.append(_event("extract_lease", started, "structured LeaseProfile validated"))

    started = perf_counter()
    cost_profile, extra_unknown = cost_profile_from_lease(profile)
    calculated = calculate_cost(cost_profile)
    costs = to_cost_breakdown(calculated, extra_unknown)
    audit.append(_event("calculate_cost", started, "Decimal arithmetic completed"))

    building, building_evidence = _building_for_request(request, deps.snapshot_root)
    audit.append(AuditEvent(
        tool="load_building_snapshot",
        status="matched" if building.status == MatchStatus.MATCHED else "unavailable",
        duration_ms=0,
        detail=building.snapshot_id,
    ))

    retrieval_corpus = [
        chunk
        for item in document_evidence
        for chunk in chunk_evidence(item)
    ]
    started = perf_counter()
    index = await SemanticIndex.build(retrieval_corpus, deps.embedding_provider)
    audit.append(_event("semantic_index", started, f"{len(retrieval_corpus)} chunks indexed"))

    final_evidence = list(document_evidence) + list(building_evidence)
    known_ids = {item.id for item in final_evidence}

    async def retrieve_tool(query: str) -> list[dict[str, Any]]:
        hits = await retrieve(query, index, top_k=5)
        for item in hits:
            if item.id not in known_ids:
                final_evidence.append(item)
                known_ids.add(item.id)
        return [item.model_dump(mode="json") for item in hits]

    async def housing_tool(_query: str) -> dict[str, Any]:
        return building.model_dump(mode="json")

    authoritative_costs = costs.model_dump(mode="json")
    authoritative_housing = building.model_dump(mode="json")
    bindings = _claim_bindings(calculated, costs, building)

    started = perf_counter()
    agent_result = await investigate_core(
        deps.investigator_model,
        deps.critic_model,
        {"retrieve": retrieve_tool, "housing": housing_tool},
        evidence=[item.model_dump(mode="json") for item in final_evidence],
        costs=authoritative_costs,
        housing=authoritative_housing,
        concern="; ".join(request.preferences),
        use_critic=use_critic,
        max_tools=max_tools,
        claim_sources=bindings,
    )
    audit.append(_event(
        "investigate_core",
        started,
        f"{agent_result['tool_calls']} tool calls; critic={'on' if use_critic else 'off'}",
    ))
    for detail in agent_result["audit"]:
        audit.append(AuditEvent(tool="publication_gate", status="recorded", duration_ms=0, detail=detail))

    findings, questions = _published_output(agent_result["findings"])
    usage = _usage(deps, index)
    status = (
        ReportStatus.COMPLETE
        if costs.complete and building.data_complete
        else ReportStatus.PARTIAL
    )
    return FinalReport(
        profile=profile,
        costs=costs,
        building=building,
        findings=findings,
        questions=questions,
        evidence=final_evidence,
        audit_events=audit,
        usage=usage,
        status=status,
    )


def _building_for_request(
    request: InvestigationRequest,
    root: Path,
) -> tuple[BuildingReport, list[Evidence]]:
    if request.address is None:
        return BuildingReport(status=MatchStatus.UNAVAILABLE, data_complete=False), []
    address = " ".join(filter(None, (
        request.address.house_number,
        request.address.street,
        request.address.borough,
        request.address.zip_code,
    )))
    summary = resolve_preset_address(address, root)
    if summary.building_id is None:
        return BuildingReport(
            status=MatchStatus.NOT_FOUND,
            address=request.address,
            data_complete=False,
        ), []
    return load_building_report(summary.building_id, root)


def _claim_bindings(
    calculated: CalculatedCosts,
    costs: Any,
    building: BuildingReport,
) -> dict[tuple[str, str], list[str]]:
    monthly_ids = list(dict.fromkeys(
        evidence_id
        for line in calculated.counted_lines
        if line.category in {"rent", "recurring_fee", "utility"}
        for evidence_id in line.evidence_ids
    ))
    term_ids = list(dict.fromkeys(
        evidence_id
        for line in calculated.counted_lines
        if line.category != "refundable_charge"
        for evidence_id in line.evidence_ids
    ))
    move_in_ids = list(dict.fromkeys(
        evidence_id
        for line in calculated.counted_lines
        if line.due_at_move_in is True
        for evidence_id in line.evidence_ids
    ))
    bindings: dict[tuple[str, str], list[str]] = {}
    if costs.known_monthly_total is not None and monthly_ids:
        bindings[("cost", "known_monthly_total")] = monthly_ids
    if costs.known_term_total is not None and term_ids:
        bindings[("cost", "known_term_total")] = term_ids
    if costs.known_move_in_cash is not None and move_in_ids:
        bindings[("cost", "known_move_in_cash")] = move_in_ids
    for key in (
        "complaint_count",
        "open_violation_count",
        "open_class_c_count",
    ):
        if getattr(building, key) is not None and building.evidence_ids:
            bindings[("housing", key)] = list(building.evidence_ids)
    return bindings


def _published_output(raw: list[dict[str, Any]]) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    questions: list[str] = []
    labels = {
        "known_monthly_total": "Known monthly total",
        "known_term_total": "Known non-refundable lease-term total",
        "known_move_in_cash": "Known move-in cash",
        "complaint_count": "Distinct complaints in the snapshot window",
        "open_violation_count": "Open HPD violations in the snapshot",
        "open_class_c_count": "Open Class C HPD violations in the snapshot",
    }
    for item in raw:
        if item["kind"] == "question":
            questions.append(item["key"])
            continue
        key = item["key"]
        value = item["value"]
        if item["kind"] == "cost":
            rendered = f"${Decimal(str(value)):,.2f}"
        else:
            rendered = f"{int(value):,}"
        findings.append(Finding(
            kind=f"{item['kind']}_{key}",
            claim=f"{labels.get(key, key.replace('_', ' ').title())}: {rendered}.",
            evidence_ids=item["evidence_ids"],
            certainty=Certainty.CONFIRMED,
        ))
    return findings, questions


def _usage(deps: InvestigationDependencies, index: SemanticIndex) -> Usage:
    providers = (
        deps.extraction_provider,
        deps.investigator_model,
        deps.critic_model,
    )
    return Usage(
        model=getattr(deps.investigator_model, "model", None),
        input_tokens=sum(int(getattr(item, "input_tokens", 0)) for item in providers),
        cached_input_tokens=sum(
            int(getattr(item, "cached_input_tokens", 0)) for item in providers
        ),
        output_tokens=sum(int(getattr(item, "output_tokens", 0)) for item in providers),
        embedding_tokens=index.embedding_tokens + index.query_tokens,
    )


def _event(tool: str, started: float, detail: str) -> AuditEvent:
    return AuditEvent(
        tool=tool,
        status="passed",
        duration_ms=max(0, round((perf_counter() - started) * 1000)),
        detail=detail,
    )
