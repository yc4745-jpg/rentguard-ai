"""Streamlit presentation layer for schema-valid reports."""

from __future__ import annotations

import asyncio
from decimal import Decimal

import streamlit as st

from .documents import DocumentFile
from .fixtures import run_investigation as run_fixture_investigation
from .investigation import run_investigation as run_live_investigation
from .schemas import AddressInput, FinalReport, InvestigationRequest


PRESETS = {
    "Example 1 - Hidden Fees": "hidden-fees",
    "Example 2 - Building Check": "building-check",
    "Example 3 - Evidence Conflict": "evidence-conflict",
}

STAGE_LABELS = {
    "parse": "Reading the lease...",
    "extract": "Extracting rent, fees, and obligations...",
    "fallback": "Full extraction is slow — switching to quick cost extraction...",
    "calculate": "Calculating supported costs...",
    "index": "Indexing lease evidence...",
    "review": "Reviewing clauses and evidence (may take up to 60 seconds)...",
    "complete": "Investigation complete",
    "partial": "Partial report ready — review the warnings",
}


def money(value: Decimal | None) -> str:
    return "Unknown" if value is None else f"${value:,.2f}"


def render_report(report: FinalReport) -> None:
    st.success(f"Investigation status: {report.status.value}")
    if any(
        event.tool == "investigate_core" and event.status == "timeout"
        for event in report.audit_events
    ):
        st.warning(
            "The independent review reached its time limit. Verified structured results "
            "and deterministic follow-up questions are shown below."
        )
    st.download_button(
        "Download report JSON",
        data=report.model_dump_json(indent=2),
        file_name="rentguard_report.json",
        mime="application/json",
    )

    st.subheader("Known costs")
    first, second, third = st.columns(3)
    first.metric("Monthly", money(report.costs.known_monthly_total))
    second.metric("Lease term", money(report.costs.known_term_total))
    third.metric("Move-in cash", money(report.costs.known_move_in_cash))
    if report.costs.unknown_fees:
        st.warning("Unknown: " + ", ".join(fee.name for fee in report.costs.unknown_fees))

    st.subheader("Findings")
    for finding in report.findings:
        with st.container(border=True):
            st.markdown(f"**{finding.kind.replace('_', ' ').title()}**")
            st.write(finding.claim)
            st.caption(
                f"Certainty: {finding.certainty.value} · Evidence: "
                + ", ".join(finding.evidence_ids)
            )

    if report.building is not None:
        st.subheader("Building history")
        st.write(
            {
                "status": report.building.status.value,
                "building_id": report.building.building_id,
                "snapshot": report.building.snapshot_id,
                "as_of": report.building.as_of,
                "complaints": report.building.complaint_count,
                "open_violations": report.building.open_violation_count,
                "open_class_c": report.building.open_class_c_count,
                "data_complete": report.building.data_complete,
            }
        )

    st.subheader("Questions to ask")
    for question in report.questions:
        st.markdown(f"- {question}")

    with st.expander("Evidence"):
        for evidence in report.evidence:
            st.markdown(f"**{evidence.id} · {evidence.source_name} · {evidence.locator}**")
            st.write(evidence.text)

    with st.expander("Audit trail"):
        st.dataframe(
            [event.model_dump(mode="json") for event in report.audit_events],
            use_container_width=True,
            hide_index=True,
        )
        st.caption(
            f"Usage: {report.usage.input_tokens} input / "
            f"{report.usage.output_tokens} output / "
            f"{report.usage.embedding_tokens} embedding tokens"
        )


def render_app() -> None:
    st.set_page_config(page_title="RentGuard AI", page_icon="🏠", layout="wide")
    st.title("RentGuard AI")
    st.caption("Evidence-backed lease and building investigation before you sign")
    st.info(
        "Built-in demos are labeled synthetic fixtures. Uploading a text-based lease runs "
        "the Gemini investigation pipeline. RentGuard is not legal advice and does not make "
        "safety guarantees."
    )

    preset_label = st.selectbox("Demo", list(PRESETS))
    concern = st.selectbox("Main concern", ["Hidden fees", "Heating", "Lease terms"])
    budget = st.number_input("Optional monthly budget", min_value=0, value=0, step=100)
    uploaded = st.file_uploader("Optional text-based lease", type=["pdf", "txt"])
    if uploaded is not None:
        st.caption(f"Selected {uploaded.name}; it will be processed in memory.")
    with st.expander("Optional NYC building address"):
        first, second = st.columns(2)
        house_number = first.text_input("House number")
        street = second.text_input("Street")
        third, fourth = st.columns(2)
        borough = third.text_input("Borough")
        zip_code = fourth.text_input("ZIP code")

    if st.button("Run investigation", type="primary"):
        address = None
        if house_number.strip() and street.strip() and borough.strip():
            address = AddressInput(
                house_number=house_number,
                street=street,
                borough=borough,
                zip_code=zip_code or None,
            )
        request = InvestigationRequest(
            preset=PRESETS[preset_label],
            address=address,
            preferences=[concern],
            budget=Decimal(budget) if budget else None,
        )
        try:
            if uploaded is None:
                with st.spinner("Loading the synthetic example..."):
                    report = asyncio.run(run_fixture_investigation(request))
            else:
                progress = st.status(STAGE_LABELS["parse"], expanded=True)

                def update_stage(stage: str) -> None:
                    progress.update(label=STAGE_LABELS.get(stage, stage), state="running")

                try:
                    report = asyncio.run(run_live_investigation(
                        request,
                        [DocumentFile(uploaded.name, uploaded.getvalue())],
                        stage_callback=update_stage,
                    ))
                except Exception:
                    progress.update(label="Investigation failed", state="error")
                    raise
                progress.update(
                    label=STAGE_LABELS[
                        "complete" if report.status.value == "complete" else "partial"
                    ],
                    state="complete",
                    expanded=False,
                )
        except Exception:
            st.error(
                "The investigation could not complete. Please retry shortly or use a "
                "built-in example while the model service is unavailable."
            )
            return
        render_report(report)

