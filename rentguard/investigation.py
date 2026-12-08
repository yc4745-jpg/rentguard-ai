"""Unified RentGuard investigation workflow."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from time import perf_counter
from typing import Any, Callable, Iterable

from .agent import investigate_core
from .costs import (
    CalculatedCosts,
    calculate_cost,
    cost_profile_from_lease,
    to_cost_breakdown,
)
from .config import Settings
from .documents import DocumentFile, parse_documents
from .extraction import (
    ExtractionProvider,
    GeminiExtractionProvider,
    GeminiQuickExtractionProvider,
    GeminiClauseRecoveryProvider,
    extract_deterministic_minimum,
    extract_lease,
)
from .housing import ROOT as HPD_ROOT
from .housing import (
    load_building_report,
    load_live_building_report,
    resolve_preset_address,
)
from .models import GeminiJsonModel, ModelResponseError
from .diagnostics import safe_error_detail
from .timing import within_budget
from .upload_check import check_upload_content
from .retrieval import (
    EmbeddingProvider,
    GeminiEmbeddingProvider,
    SemanticIndex,
    chunk_evidence,
    retrieve,
)
from .schemas import (
    AddressInput,
    AuditEvent,
    BuildingReport,
    Certainty,
    CostBreakdown,
    Evidence,
    FinalReport,
    Finding,
    InvestigationRequest,
    LeaseProfile,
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
    fallback_extraction_provider: ExtractionProvider | None = None
    clause_recovery_provider: Any | None = None
    snapshot_root: Path = HPD_ROOT
    extraction_timeout_seconds: float = 70.0
    fallback_extraction_timeout_seconds: float = 25.0
    agent_timeout_seconds: float = 180.0
    pipeline_timeout_seconds: float = 270.0
    clause_recovery_timeout_seconds: float = 30.0
    index_timeout_seconds: float = 30.0
    live_hpd_lookup: Callable[[AddressInput], tuple[BuildingReport, list[Evidence]]] | None = None
    hpd_timeout_seconds: float = 40.0


def production_dependencies() -> InvestigationDependencies:
    settings = Settings.from_env()
    return InvestigationDependencies(
        extraction_provider=GeminiExtractionProvider(),
        fallback_extraction_provider=GeminiQuickExtractionProvider(),
        clause_recovery_provider=GeminiClauseRecoveryProvider(),
        embedding_provider=GeminiEmbeddingProvider(),
        investigator_model=GeminiJsonModel(role="investigator"),
        critic_model=GeminiJsonModel(role="critic"),
        extraction_timeout_seconds=settings.extraction_timeout_seconds,
        fallback_extraction_timeout_seconds=settings.fallback_extraction_timeout_seconds,
        agent_timeout_seconds=settings.agent_timeout_seconds,
        pipeline_timeout_seconds=settings.pipeline_timeout_seconds,
        live_hpd_lookup=load_live_building_report,
    )


async def run_investigation(
    request: InvestigationRequest,
    files: Iterable[DocumentFile | Path | Any],
    *,
    dependencies: InvestigationDependencies | None = None,
    use_critic: bool = True,
    max_tools: int = 4,
    stage_callback: Callable[[str], None] | None = None,
) -> FinalReport:
    """Run parsing, extraction, arithmetic, retrieval, HPD, review, and gating."""
    deps = dependencies or production_dependencies()
    audit: list[AuditEvent] = []
    deadline = perf_counter() + deps.pipeline_timeout_seconds

    _stage(stage_callback, "parse")
    started = perf_counter()
    document_evidence = parse_documents(files)
    audit.append(_event("parse_documents", started, f"{len(document_evidence)} evidence items"))

    _stage(stage_callback, "check_upload")
    started = perf_counter()
    upload_check = check_upload_content(document_evidence)
    audit.append(_event(
        "check_upload", started,
        ("Only related attachments or excerpts were identified; upload the main lease for a full review."
         if upload_check.limited else
         f"{len(upload_check.lease_files)} lease document(s), {len(upload_check.supporting_files)} supporting document(s); rule-based content check"),
        status="limited" if upload_check.limited else "passed",
    ))

    _stage(stage_callback, "extract")
    started = perf_counter()
    used_extraction_fallback = False
    fallback_label = "quick extraction fallback"
    try:
        profile = await within_budget(
            extract_lease(document_evidence, deps.extraction_provider),
            deps.extraction_timeout_seconds, deadline,
        )
    except Exception as extraction_error:
        extraction_timed_out = isinstance(extraction_error, TimeoutError)
        audit.append(_event(
            "extract_lease",
            started,
            ("timed out at the extraction or overall review deadline"
             if extraction_timed_out else safe_error_detail(extraction_error, role="extraction")),
            status="timeout" if extraction_timed_out else "fallback",
        ))
        if deps.fallback_extraction_provider is None:
            _stage(stage_callback, "fallback")
            profile = extract_deterministic_minimum(document_evidence)
            fallback_label = "deterministic local extraction"
            audit.append(_event(
                "extract_lease_deterministic",
                perf_counter(),
                "model fallback unavailable; local extraction attempted; check returned fields",
                status="fallback",
            ))
        else:
            _stage(stage_callback, "fallback")
            fallback_started = perf_counter()
            try:
                profile = await within_budget(
                    extract_lease(document_evidence, deps.fallback_extraction_provider),
                    deps.fallback_extraction_timeout_seconds, deadline,
                )
            except Exception as fallback_error:
                audit.append(_event(
                    "extract_lease_fallback",
                    fallback_started,
                    ("timed out at the quick extraction or overall review deadline"
                     if isinstance(fallback_error, TimeoutError)
                     else safe_error_detail(fallback_error, role="quick_extraction")),
                    status="timeout" if isinstance(fallback_error, TimeoutError) else "fallback",
                ))
                deterministic_started = perf_counter()
                profile = extract_deterministic_minimum(document_evidence)
                fallback_label = "deterministic local extraction"
                audit.append(_event(
                    "extract_lease_deterministic",
                    deterministic_started,
                    "both model extractors unavailable; local extraction attempted; check returned fields",
                    status="fallback",
                ))
            else:
                audit.append(_event(
                    "extract_lease_fallback",
                    fallback_started,
                    "minimal cost profile validated",
                    status="fallback",
                ))
        used_extraction_fallback = True
        profile.unknown_fields = list(dict.fromkeys([
            *profile.unknown_fields,
            ("Deep lease extraction timed out; clauses and conflicts may be incomplete."
             if extraction_timed_out else
             "Deep lease extraction unavailable; clauses and conflicts may be incomplete."),
        ]))
    if not used_extraction_fallback:
        audit.append(_event("extract_lease", started, "structured LeaseProfile validated"))

    if used_extraction_fallback and fallback_label != "deterministic local extraction" and deps.clause_recovery_provider is not None:
        _stage(stage_callback, "clause_recovery")
        recovery_started = perf_counter()
        try:
            recovered = await within_budget(
                deps.clause_recovery_provider.extract_clauses(document_evidence),
                deps.clause_recovery_timeout_seconds, deadline,
            )
            known_ids = {item.id for item in document_evidence}
            for item in [*recovered.clauses, *recovered.conflicts]:
                if not item.evidence_ids or not set(item.evidence_ids) <= known_ids:
                    raise ValueError("Clause recovery returned unsupported references")
            profile.clauses = recovered.clauses
            profile.conflicts = recovered.conflicts
            audit.append(_event("recover_clauses", recovery_started, f"{len(recovered.clauses)} cited clauses recovered; monetary fields unchanged"))
        except Exception as exc:
            audit.append(_event("recover_clauses", recovery_started, safe_error_detail(exc, role="clause_recovery"),
                                status="timeout" if isinstance(exc, TimeoutError) else "fallback"))

    _stage(stage_callback, "calculate")
    started = perf_counter()
    cost_profile, extra_unknown = cost_profile_from_lease(profile)
    calculated = calculate_cost(cost_profile)
    costs = to_cost_breakdown(calculated, extra_unknown)
    audit.append(_event("calculate_cost", started, "Decimal arithmetic completed"))

    if request.address is not None and upload_check.property_state in {None, "NY"}:
        _stage(stage_callback, "housing")
    if upload_check.property_state not in {None, "NY"}:
        building = BuildingReport(
            status=MatchStatus.UNAVAILABLE, address=request.address, data_complete=False,
        )
        building_evidence = []
        building_source = "Property is outside New York; NYC HPD lookup skipped"
    else:
        try:
            building, building_evidence, building_source = await within_budget(
                _building_for_request(request, deps), deps.hpd_timeout_seconds + 1, deadline,
            )
        except TimeoutError:
            building = BuildingReport(status=MatchStatus.UNAVAILABLE, address=request.address, data_complete=False)
            building_evidence = []
            building_source = "Building lookup did not finish within the available review budget"
    audit.append(AuditEvent(
        tool="load_building_snapshot",
        status="matched" if building.status == MatchStatus.MATCHED else "unavailable",
        duration_ms=0,
        detail=building_source,
    ))

    if fallback_label == "deterministic local extraction" and used_extraction_fallback:
        final_evidence = list(document_evidence) + list(building_evidence)
        bindings = _claim_bindings(calculated, costs, building)
        raw_findings = _authoritative_fallback_findings(
            bindings,
            costs.model_dump(mode="json"),
            building.model_dump(mode="json"),
        )
        findings, questions = _published_output(raw_findings)
        questions.extend(_fallback_questions(profile, costs, building))
        questions.extend(_scope_questions(upload_check.property_state, upload_check.references_attachments))
        questions.append(
            "Full model extraction did not finish; only explicit local fields are shown. "
            "Retry for clauses, conflicts, Semantic RAG, and Critic review."
        )
        questions = list(dict.fromkeys(questions))
        if upload_check.limited:
            questions = _merge_questions([
                "Can you provide the complete main lease and its selected terms, alongside these supporting documents?"
            ], questions)
        audit.extend([
            AuditEvent(
                tool="semantic_index",
                status="skipped",
                duration_ms=0,
                detail=fallback_label,
            ),
            AuditEvent(
                tool="investigate_core",
                status="skipped",
                duration_ms=0,
                detail=f"{fallback_label}; deterministic findings only",
            ),
        ])
        report = FinalReport(
            profile=profile,
            costs=costs,
            building=building,
            findings=findings,
            questions=questions,
            evidence=final_evidence,
            audit_events=audit,
            usage=_usage(deps, audit=audit),
            status=ReportStatus.PARTIAL,
            property_state=upload_check.property_state,
            references_attachments=upload_check.references_attachments,
        )
        _stage(stage_callback, "partial")
        return report

    _stage(stage_callback, "index")
    retrieval_corpus = [
        chunk
        for item in document_evidence
        for chunk in chunk_evidence(item)
    ]
    started = perf_counter()
    index = None
    index_error = None
    try:
        index = await within_budget(
            SemanticIndex.build(retrieval_corpus, deps.embedding_provider),
            deps.index_timeout_seconds, deadline,
        )
        audit.append(_event("semantic_index", started, f"{len(retrieval_corpus)} chunks indexed"))
    except Exception as exc:
        index_error = exc
        audit.append(_event(
            "semantic_index", started, safe_error_detail(exc, role="semantic_index"),
            status="timeout" if isinstance(exc, TimeoutError) else "fallback",
        ))

    final_evidence = list(document_evidence) + list(building_evidence)
    known_ids = {item.id for item in final_evidence}

    async def retrieve_tool(query: str) -> list[dict[str, Any]]:
        retrieved_started = perf_counter()
        try:
            hits = await retrieve(query, index, top_k=5)
        except BaseException as exc:
            audit.append(_event("retrieve", retrieved_started, safe_error_detail(exc, role="retrieval"), status="fallback"))
            raise
        audit.append(_event("retrieve", retrieved_started, f"{len(hits)} evidence hits"))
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
    agent_review_degraded = False
    agent_budget = min(deps.agent_timeout_seconds, max(0.0, deadline - perf_counter()))

    def traced_model(role, model):
        async def call(instructions, context):
            call_started = perf_counter()
            try:
                result = await model(instructions, context)
            except asyncio.CancelledError:
                audit.append(_event(role + "_call", call_started, "Cancelled at the agent or overall review deadline", status="timeout"))
                raise
            except Exception as exc:
                audit.append(_event(role + "_call", call_started, safe_error_detail(exc, role=role), status="fallback"))
                raise
            audit.append(_event(role + "_call", call_started, "Response returned; content still requires validation"))
            return result
        return call

    try:
        if index_error is not None:
            raise RuntimeError("Semantic index unavailable") from index_error
        agent_result = await within_budget(
            investigate_core(
                traced_model("investigator", deps.investigator_model),
                traced_model("critic", deps.critic_model),
                {"retrieve": retrieve_tool, "housing": housing_tool},
                evidence=[item.model_dump(mode="json") for item in final_evidence],
                costs=authoritative_costs,
                housing=authoritative_housing,
                concern="; ".join(request.preferences),
                use_critic=use_critic,
                max_tools=max_tools,
                claim_sources=bindings,
                stage_callback=stage_callback,
            ),
            deps.agent_timeout_seconds, deadline,
        )
        tool_failures = any(
            item.startswith("Tool unavailable:") or item == "Blocked tool call"
            for item in agent_result["audit"]
        )
        agent_review_degraded = tool_failures
        audit.append(_event(
            "investigate_core",
            started,
            f"{agent_result['tool_calls']} tool calls; critic={'on' if use_critic else 'off'}",
            status="fallback" if tool_failures else "passed",
        ))
    except TimeoutError:
        agent_review_degraded = True
        agent_result = {
            "findings": _authoritative_fallback_findings(
                bindings,
                authoritative_costs,
                authoritative_housing,
            ),
            "audit": ["Model review timed out; deterministic authoritative fallback used"],
            "tool_calls": 0,
        }
        audit.append(_event(
            "investigate_core",
            started,
            f"timed out after {agent_budget:.3f} seconds available; configured agent cap={deps.agent_timeout_seconds:g}s; overall budget={deps.pipeline_timeout_seconds:g}s",
            status="timeout",
        ))
    except Exception as exc:
        agent_review_degraded = True
        agent_result = {
            "findings": _authoritative_fallback_findings(
                bindings,
                authoritative_costs,
                authoritative_housing,
            ),
            "audit": [
                "Model review was unavailable; deterministic authoritative fallback used"
            ],
            "tool_calls": 0,
        }
        detail = safe_error_detail(exc, role="agent_review")
        if isinstance(exc, ModelResponseError):
            detail += f"; role={exc.role}; reason={exc.reason}; code={exc.code}"
        if index_error is not None:
            detail += "; semantic index unavailable"
        audit.append(_event(
            "investigate_core",
            started,
            f"{detail}; deterministic fallback published",
            status="fallback",
        ))
    for detail in agent_result["audit"]:
        audit.append(AuditEvent(tool="publication_gate", status="recorded", duration_ms=0, detail=detail))

    _stage(stage_callback, "finalize")
    findings, questions = _published_output(agent_result["findings"])
    # Missing facts need questions even when the agent returns successfully.
    questions = _merge_questions(_fallback_questions(profile, costs, building), questions)
    questions = _merge_questions(
        _scope_questions(upload_check.property_state, upload_check.references_attachments),
        questions,
    )
    if used_extraction_fallback:
        questions = _merge_questions([
            "Full extraction used recovery. Available clauses and costs are shown, "
            "but the complete profile was not verified; check open items against the original lease."
        ], questions)
    if upload_check.limited:
        questions = _merge_questions([
            "Can you provide the complete main lease and its selected terms, alongside these supporting documents?"
        ], questions)
    usage = _usage(deps, index, audit=audit)
    status = (
        ReportStatus.COMPLETE
        if costs.complete and (request.address is None or building.data_complete) and not agent_review_degraded
        and not upload_check.limited and not used_extraction_fallback
        else ReportStatus.PARTIAL
    )
    report = FinalReport(
        profile=profile,
        costs=costs,
        building=building,
        findings=findings,
        questions=questions,
        evidence=final_evidence,
        audit_events=audit,
        usage=usage,
        status=status,
        property_state=upload_check.property_state,
        references_attachments=upload_check.references_attachments,
    )
    _stage(stage_callback, "complete" if status == ReportStatus.COMPLETE else "partial")
    return report


def _scope_questions(property_state: str | None, references_attachments: bool) -> list[str]:
    questions = []
    if property_state not in {None, "NY"}:
        questions.append(
            "The lease identifies a property outside New York. NYC HPD building data and "
            "NYC-specific rules do not apply; check the relevant local rules separately."
        )
    if references_attachments:
        questions.append(
            "The lease references attachments or riders. Do you have all of them, "
            "including any fee or move-out schedule, to review together?"
        )
    return questions


async def _building_for_request(
    request: InvestigationRequest,
    deps: InvestigationDependencies,
) -> tuple[BuildingReport, list[Evidence], str]:
    if request.address is None:
        return (
            BuildingReport(status=MatchStatus.UNAVAILABLE, data_complete=False),
            [],
            "address unavailable; contract-only mode",
        )
    live_error: Exception | None = None
    if request.mode == "live" and deps.live_hpd_lookup is not None:
        try:
            building, evidence = await asyncio.wait_for(
                asyncio.to_thread(deps.live_hpd_lookup, request.address),
                timeout=deps.hpd_timeout_seconds,
            )
            return building, evidence, "live NYC HPD Open Data query"
        except Exception as exc:
            live_error = exc
    address = " ".join(filter(None, (
        request.address.house_number,
        request.address.street,
        request.address.borough,
        request.address.zip_code,
    )))
    summary = resolve_preset_address(address, deps.snapshot_root)
    if summary.building_id is None:
        status = MatchStatus.UNAVAILABLE if live_error is not None else MatchStatus.NOT_FOUND
        detail = (
            f"live HPD unavailable ({type(live_error).__name__}); no snapshot fallback"
            if live_error is not None
            else "no exact verified snapshot match"
        )
        return BuildingReport(
            status=status,
            address=request.address,
            data_complete=False,
        ), [], detail
    report, evidence = load_building_report(summary.building_id, deps.snapshot_root)
    detail = (
        f"live HPD unavailable ({type(live_error).__name__}); frozen snapshot fallback"
        if live_error is not None
        else f"frozen snapshot {summary.building_id}"
    )
    return report, evidence, detail


def _authoritative_fallback_findings(
    bindings: dict[tuple[str, str], list[str]],
    costs: dict[str, Any],
    housing: dict[str, Any],
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for (kind, key), evidence_ids in bindings.items():
        source = costs if kind == "cost" else housing
        value = source.get(key)
        if value is None:
            continue
        item: dict[str, Any] = {
            "kind": kind,
            "key": key,
            "value": value,
            "evidence_ids": list(evidence_ids),
        }
        if kind == "housing":
            item["building_id"] = housing.get("building_id")
        findings.append(item)
    return findings


def _fallback_questions(
    profile: LeaseProfile,
    costs: CostBreakdown,
    building: BuildingReport,
) -> list[str]:
    """Create questions from unresolved facts, independently of model success."""
    questions: list[str] = []
    field_questions = {
        "rent": "What is the exact monthly rent, and when is the first payment due?",
        "deposit": "What security deposit amount is required, and when must it be paid?",
        "term_months": "What is the initial lease term and renewal period?",
        "rent_due_at_move_in": "Is the first month's rent due at signing or at move-in?",
        "deposit_due_at_move_in": "Is the security deposit due at signing or at move-in?",
        "fixed_monthly_throughout_term": (
            "Does the monthly payment stay fixed for the full lease term?"
        ),
    }
    unknown_fields = set(profile.unknown_fields)
    for field in ("rent", "deposit", "term_months"):
        if getattr(profile, field) is None:
            unknown_fields.add(field)
    for field in field_questions:
        if field not in unknown_fields:
            continue
        if field == "rent_due_at_move_in" and "rent" in unknown_fields:
            continue
        if field == "deposit_due_at_move_in" and "deposit" in unknown_fields:
            continue
        question = field_questions.get(field)
        if question:
            questions.append(question)

    for fee in costs.unknown_fees:
        if fee.name.casefold() in {"base rent", "rent", "security deposit", "deposit"}:
            continue
        questions.append(
            f"What is the amount and payment timing for {fee.name}?"
        )
    for fee in costs.unclassified_fees:
        questions.append(f"Does {fee.name} apply to this tenant during the initial term, and under what conditions?")

    for conflict in profile.conflicts:
        questions.append(
            f"Which stated value controls for {conflict.field}: "
            + " or ".join(conflict.candidates)
            + "?"
        )

    if costs.monthly_is_partial and not questions:
        questions.append(
            "Which recurring charges or utilities are missing from the known monthly subtotal?"
        )
    if costs.term_is_partial:
        questions.append("Does the payment schedule change during the lease term?")
    if costs.move_in_is_partial:
        questions.append("Which charges are due at signing or move-in?")
    if not building.data_complete and building.status != MatchStatus.UNAVAILABLE:
        questions.append("Can the building address be confirmed before relying on its history?")
    if not questions:
        questions.append(
            "Which renewal, termination, and additional-fee clauses should be confirmed before signing?"
        )
    return list(dict.fromkeys(questions))[:6]


def _merge_questions(required: list[str], generated: list[str]) -> list[str]:
    """Keep grounded questions first; retain distinct model follow-ups."""
    result: list[str] = []
    seen: set[str] = set()
    for question in required + generated:
        question = question.strip()
        key = " ".join(question.casefold().rstrip("?.!").split())
        if key and key not in seen:
            result.append(question)
            seen.add(key)
    return result[:10]


def _stage(callback: Callable[[str], None] | None, stage: str) -> None:
    if callback is not None:
        callback(stage)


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


def _usage(
    deps: InvestigationDependencies,
    index: SemanticIndex | None = None,
    *, audit: Iterable[AuditEvent] = (),
) -> Usage:
    providers = (
        deps.extraction_provider,
        deps.fallback_extraction_provider,
        deps.clause_recovery_provider,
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
        embedding_tokens=(index.embedding_tokens + index.query_tokens) if index else 0,
        model_calls_attempted=sum(int(getattr(item, "calls_attempted", 0)) for item in providers),
        usage_incomplete=(any(bool(getattr(item, "usage_incomplete", False)) for item in providers)
                          or any(event.status in {"timeout", "fallback"} and event.tool in {
                              "extract_lease", "extract_lease_fallback", "investigate_core", "semantic_index"
                          } for event in audit)),
    )


def _event(
    tool: str,
    started: float,
    detail: str,
    *,
    status: str = "passed",
) -> AuditEvent:
    return AuditEvent(
        tool=tool,
        status=status,
        duration_ms=max(0, round((perf_counter() - started) * 1000)),
        detail=detail,
    )
