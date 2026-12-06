"""Streamlit presentation layer for schema-valid reports."""

from __future__ import annotations

import asyncio
from decimal import Decimal

import streamlit as st

from .fixtures import run_investigation
from .schemas import FinalReport, InvestigationRequest


PRESETS = {
    "Example 1 - Hidden Fees": "hidden-fees",
    "Example 2 - Building Check": "building-check",
    "Example 3 - Evidence Conflict": "evidence-conflict",
}


def money(value: Decimal | None) -> str:
    return "Unknown" if value is None else f"${value:,.2f}"


def render_report(report: FinalReport) -> None:
    st.success(f"Investigation status: {report.status.value}")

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
            f"Fixture usage: {report.usage.input_tokens} input / "
            f"{report.usage.output_tokens} output / "
            f"{report.usage.embedding_tokens} embedding tokens"
        )


def render_app() -> None:
    st.set_page_config(page_title="RentGuard AI", page_icon="🏠", layout="wide")
    st.title("RentGuard AI")
    st.caption("Evidence-backed lease and building investigation before you sign")
    st.info(
        "Phase 0 uses clearly labeled synthetic fixtures. It does not provide legal advice "
        "or make safety guarantees."
    )

    preset_label = st.selectbox("Demo", list(PRESETS))
    concern = st.selectbox("Main concern", ["Hidden fees", "Heating", "Lease terms"])
    budget = st.number_input("Optional monthly budget", min_value=0, value=0, step=100)
    uploaded = st.file_uploader("Optional text-based lease", type=["pdf", "txt"])
    if uploaded is not None:
        st.caption(f"Selected {uploaded.name}; fixture mode does not parse uploads yet.")

    if st.button("Run investigation", type="primary"):
        request = InvestigationRequest(
            preset=PRESETS[preset_label],
            preferences=[concern],
            budget=Decimal(budget) if budget else None,
        )
        with st.spinner("Checking the evidence..."):
            report = asyncio.run(run_investigation(request))
        render_report(report)

