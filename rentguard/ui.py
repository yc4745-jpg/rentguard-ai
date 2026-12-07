"""Streamlit presentation layer for schema-valid reports."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from html import escape
import logging

import streamlit as st

from .documents import DocumentFile, DocumentParseError
from .fixtures import run_investigation as run_fixture_investigation
from .investigation import run_investigation as run_live_investigation
from .schemas import (
    AddressInput,
    FinalReport,
    InvestigationRequest,
    LeaseClause,
    MatchStatus,
)


PRESETS = {
    "Hidden fees": "hidden-fees",
    "Building history": "building-check",
    "Conflicting evidence": "evidence-conflict",
}

STAGE_LABELS = {
    "parse": "Reading your lease",
    "extract": "Organizing rent, fees, and obligations",
    "fallback": "The full review is taking longer — recovering the essentials",
    "calculate": "Checking the supported costs",
    "index": "Preparing clause-level evidence",
    "review": "Investigator and Critic are reviewing the evidence (up to 60 seconds)",
    "complete": "Your review is ready",
    "partial": "Your review is ready with a few open items",
}

logger = logging.getLogger(__name__)

_THEME = """
<style>
:root {
  --rg-ink: #17231d;
  --rg-muted: #647069;
  --rg-paper: #f6f3ec;
  --rg-card: #fffdf8;
  --rg-line: #ddd9ce;
  --rg-forest: #285747;
  --rg-forest-dark: #183d32;
  --rg-sage: #dfeae3;
  --rg-sage-soft: #edf3ef;
  --rg-clay: #aa5b3e;
  --rg-clay-soft: #f5e6de;
  --rg-gold-soft: #f2ead3;
}

html, body, [class*="css"] {
  font-family: Inter, ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: var(--rg-ink);
}
[data-testid="stAppViewContainer"], [data-testid="stMain"] { color: var(--rg-ink) !important; }
[data-testid="stAppViewContainer"] {
  background: radial-gradient(circle at 78% -10%, rgba(197, 218, 204, .42), transparent 32rem), var(--rg-paper);
}
[data-testid="stHeader"], [data-testid="stToolbar"], #MainMenu, footer { display: none !important; }
.block-container { max-width: 1160px; padding: 1.25rem 2rem 5rem; }
h1, h2, h3 { color: var(--rg-ink) !important; letter-spacing: -.025em; }
h1, h2 { font-family: Georgia, "Times New Roman", serif !important; font-weight: 500 !important; }
h2 { font-size: 2rem !important; margin-top: 1.1rem !important; }
h3 { font-size: 1.05rem !important; }
p, label, [data-testid="stCaptionContainer"] { line-height: 1.55; }

.rg-nav { display: flex; align-items: center; justify-content: space-between; padding: .35rem 0 1.4rem; border-bottom: 1px solid rgba(46, 62, 53, .13); }
.rg-brand { display: flex; align-items: center; gap: .7rem; color: var(--rg-ink) !important; font-weight: 750; letter-spacing: -.02em; }
.rg-brand span { color: var(--rg-ink) !important; }
.rg-mark { width: 34px; height: 34px; display: grid; place-items: center; border-radius: 11px; color: #fff; background: var(--rg-forest); font-family: Georgia, serif; font-size: .95rem; box-shadow: 0 5px 16px rgba(31, 79, 63, .18); }
.rg-nav-note { color: var(--rg-muted); font-size: .82rem; }
.rg-hero { padding: 4.2rem 0 2.7rem; max-width: 850px; }
.rg-eyebrow { color: var(--rg-forest); font-size: .76rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; margin-bottom: 1rem; }
.rg-hero h1 { font-size: clamp(3rem, 7vw, 5.35rem); line-height: .99; margin: 0 0 1.35rem; max-width: 820px; }
.rg-hero p { max-width: 680px; color: #4e5b54; font-size: 1.12rem; margin: 0; }
.rg-trust-row { display: flex; gap: .6rem; flex-wrap: wrap; margin-top: 1.6rem; }
.rg-chip { display: inline-flex; align-items: center; gap: .4rem; padding: .46rem .7rem; border: 1px solid #d5ddd7; border-radius: 999px; background: rgba(255,255,255,.48); color: #42534a; font-size: .78rem; font-weight: 650; }
.rg-dot { width: 6px; height: 6px; border-radius: 50%; background: #4e816d; }

.st-key-rg-input-card { background: rgba(255, 253, 248, .93); border: 1px solid var(--rg-line); border-radius: 24px; padding: 1.5rem 1.55rem 1.35rem; box-shadow: 0 18px 55px rgba(41, 53, 47, .08); }
.st-key-rg-input-card p, .st-key-rg-input-card label, .st-key-rg-input-card span { color: #34423a !important; }
.rg-card-heading { margin-bottom: .9rem; }
.rg-card-heading h3 { font-size: 1.35rem !important; margin: 0 0 .2rem !important; }
.rg-card-heading p { color: var(--rg-muted); margin: 0; font-size: .9rem; }
[data-testid="stFileUploaderDropzone"] { background: #f7faf7 !important; border: 1.5px dashed #a9bdb2 !important; border-radius: 17px !important; min-height: 132px; }
[data-testid="stFileUploaderDropzone"] button { border-radius: 999px !important; background: var(--rg-forest-dark) !important; color: #fff !important; border: 0 !important; }
[data-testid="stFileUploaderDropzone"] small, [data-testid="stFileUploaderDropzone"] span { color: var(--rg-muted) !important; }
.stSelectbox > div > div, .stNumberInput > div > div, .stTextInput > div > div { border-radius: 12px !important; }
div[data-baseweb="select"] > div, div[data-baseweb="input"], [data-testid="stNumberInputContainer"] { background: #fffdf8 !important; color: var(--rg-ink) !important; border-color: #c8ccc7 !important; }
div[data-baseweb="select"] *, div[data-baseweb="input"] *, [data-testid="stNumberInputContainer"] * { color: var(--rg-ink) !important; }
[data-testid="stTextInputRootElement"], [data-testid="stSelectbox"] .react-aria-ComboBox > div { background: #fffdf8 !important; color: var(--rg-ink) !important; border-color: #c8ccc7 !important; }
[data-testid="stTextInputRootElement"] input, [data-testid="stSelectbox"] input { color: var(--rg-ink) !important; -webkit-text-fill-color: var(--rg-ink) !important; }
[data-testid="stTextInputRootElement"] input::placeholder, [data-testid="stSelectbox"] input::placeholder { color: #7b867f !important; opacity: 1 !important; -webkit-text-fill-color: #7b867f !important; }
input { color: var(--rg-ink) !important; -webkit-text-fill-color: var(--rg-ink) !important; }
[data-testid="stWidgetLabel"] p, [data-testid="stWidgetLabel"] label, .st-key-rg-input-card label { color: #34423a !important; opacity: 1 !important; }
[data-testid="stExpander"] { border: 1px solid var(--rg-line) !important; border-radius: 14px !important; background: rgba(255,255,255,.38); }
[data-testid="stExpander"] summary, [data-testid="stExpander"] p { color: #34423a !important; }
.stButton > button[kind="primary"] { width: 100%; min-height: 3.2rem; border-radius: 999px !important; background: var(--rg-forest) !important; border-color: var(--rg-forest) !important; color: white !important; font-weight: 750 !important; box-shadow: 0 8px 20px rgba(40, 87, 71, .18); transition: transform .15s ease, box-shadow .15s ease, background .15s ease; }
.stButton > button[kind="primary"] p, [data-testid="stFileUploaderDropzone"] button p, [data-testid="stFileUploaderDropzone"] button span { color: #fff !important; }
.stButton > button[kind="primary"]:hover { transform: translateY(-1px); background: var(--rg-forest-dark) !important; box-shadow: 0 11px 25px rgba(40, 87, 71, .24); }
.rg-privacy { color: var(--rg-muted); font-size: .76rem; margin: .8rem .15rem 0; }
.rg-divider { height: 1px; background: var(--rg-line); margin: 3.8rem 0 2.8rem; }

.rg-report-kicker { color: var(--rg-forest); font-weight: 800; font-size: .75rem; letter-spacing: .11em; text-transform: uppercase; }
.rg-report-title { color: var(--rg-ink) !important; font-family: Georgia, serif; font-size: 2.6rem; letter-spacing: -.035em; margin: .25rem 0 .45rem; }
.rg-report-subtitle { color: var(--rg-muted); margin-bottom: 1.1rem; }
.rg-status { display: flex; gap: .8rem; align-items: flex-start; padding: 1rem 1.1rem; border-radius: 15px; margin: .7rem 0 1.2rem; border: 1px solid; }
.rg-status strong { color: var(--rg-ink) !important; display: block; margin-bottom: .12rem; }
.rg-status span { color: #516057; font-size: .88rem; }
.rg-status.partial { background: var(--rg-gold-soft); border-color: #dfd0a7; }
.rg-status.complete { background: var(--rg-sage-soft); border-color: #cadcd2; }
.rg-status-icon { width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; background: #fff; font-weight: 800; flex: 0 0 auto; }
.stDownloadButton > button { border-radius: 999px !important; border-color: #aeb9b2 !important; background: var(--rg-card) !important; color: var(--rg-forest-dark) !important; font-weight: 700 !important; }
.stDownloadButton > button p, .stDownloadButton > button span { color: var(--rg-forest-dark) !important; }
[data-testid="stMetric"] { background: var(--rg-card); border: 1px solid var(--rg-line); border-radius: 18px; padding: 1rem 1.05rem; box-shadow: 0 7px 20px rgba(32, 47, 39, .04); }
[data-testid="stMetricLabel"] { color: var(--rg-muted); }
[data-testid="stMetricValue"] { color: var(--rg-ink); font-family: Georgia, serif; letter-spacing: -.035em; }
.rg-unknowns { margin-top: .8rem; padding: .9rem 1rem; border-radius: 14px; background: var(--rg-clay-soft); color: #70412f; border-left: 3px solid var(--rg-clay); font-size: .88rem; }
[class*="st-key-rg-finding-"] { background: var(--rg-card); border: 1px solid var(--rg-line); border-radius: 17px; padding: 1rem 1.1rem; margin-bottom: .7rem; }
.rg-finding-meta { color: var(--rg-forest); text-transform: uppercase; letter-spacing: .09em; font-size: .7rem; font-weight: 800; }
.rg-evidence-ref { color: var(--rg-muted); font-size: .76rem; }
.rg-cost-only { margin: .8rem 0 1.2rem; padding: 1rem 1.05rem; border-radius: 15px; background: var(--rg-clay-soft); border: 1px solid #e3c2b2; color: #70412f; }
.rg-cost-only strong { display: block; color: #633825 !important; margin-bottom: .2rem; }
[class*="st-key-rg-clause-"] { background: var(--rg-card); border: 1px solid var(--rg-line); border-radius: 17px; padding: 1rem 1.1rem; margin-bottom: .7rem; box-shadow: 0 6px 18px rgba(32, 47, 39, .035); }
.rg-clause-meta { color: var(--rg-clay); text-transform: uppercase; letter-spacing: .09em; font-size: .68rem; font-weight: 800; }
.rg-clause-title { color: var(--rg-ink) !important; font-family: Georgia, serif; font-size: 1.25rem; margin: .2rem 0 .35rem; }
.rg-building-note { padding: .85rem 1rem; background: var(--rg-sage-soft); border-radius: 13px; color: #3f5449; font-size: .86rem; }
.rg-question { display: grid; grid-template-columns: 30px 1fr; gap: .65rem; align-items: start; padding: .85rem 0; border-bottom: 1px solid var(--rg-line); }
.rg-question:last-child { border-bottom: 0; }
.rg-question-num { width: 27px; height: 27px; display: grid; place-items: center; border-radius: 9px; background: var(--rg-sage); color: var(--rg-forest-dark); font-size: .75rem; font-weight: 800; }
.rg-footnote { margin-top: 3rem; padding-top: 1rem; border-top: 1px solid var(--rg-line); color: var(--rg-muted); font-size: .75rem; }

@media (max-width: 700px) {
  .block-container { padding: .8rem 1rem 3rem; }
  .rg-nav-note { display: none; }
  .rg-hero { padding: 2.7rem 0 1.8rem; }
  .rg-hero h1 { font-size: 3.15rem; }
  .st-key-rg-input-card { padding: 1rem; border-radius: 19px; }
  .rg-report-title { font-size: 2.1rem; }
}
</style>
"""


def money(value: Decimal | None) -> str:
    return "Unknown" if value is None else f"${value:,.2f}"


def review_error_message(error: Exception) -> str:
    """Return actionable copy without exposing unexpected service details."""
    if isinstance(error, DocumentParseError):
        detail = str(error)
        if "no extractable text" in detail or "has no extractable text" in detail:
            return (
                f"We couldn't read this document. {detail} "
                "RentGuard currently needs a searchable PDF with selectable text. "
                "Run OCR or export the lease as a searchable PDF or UTF-8 TXT, then try again."
            )
        return f"We couldn't read this document. {detail}"
    return (
        "We couldn't complete the review just now. Try again shortly, or open "
        "one of the sample reviews while the model service recovers."
    )


_FOCUS_KEYWORDS = {
    "Hidden fees": ("fee", "charge", "payment", "rent", "utility", "deposit", "late", "penalty"),
    "Heating and repairs": ("heat", "repair", "maintenance", "damage", "utility", "habitability"),
    "Lease terms": ("term", "renew", "terminat", "notice", "sublet", "assign", "access", "rule"),
}


def rank_clauses(clauses: list[LeaseClause], focus: str | None) -> list[LeaseClause]:
    """Put clauses related to the renter's selected focus first, preserving ties."""
    keywords = _FOCUS_KEYWORDS.get(focus or "", ())
    if not keywords:
        return list(clauses)
    indexed = list(enumerate(clauses))
    return [
        clause
        for _, clause in sorted(
            indexed,
            key=lambda item: (
                -sum(
                    keyword in f"{item[1].name} {item[1].summary}".casefold()
                    for keyword in keywords
                ),
                item[0],
            ),
        )
    ]


def clause_review_unavailable(report: FinalReport) -> bool:
    return any(
        event.tool == "semantic_index" and event.status == "skipped"
        for event in report.audit_events
    )


def _inject_theme() -> None:
    st.markdown(_THEME, unsafe_allow_html=True)


def _render_header() -> None:
    st.markdown(
        """
        <div class="rg-nav">
          <div class="rg-brand"><div class="rg-mark">RG</div><span>RentGuard</span></div>
          <div class="rg-nav-note">A calmer way to read the fine print</div>
        </div>
        <section class="rg-hero">
          <div class="rg-eyebrow">Before you sign</div>
          <h1>Know what your lease is really asking of you.</h1>
          <p>Bring the fine print into focus: expected costs, unclear obligations,
          building history, and the questions worth asking your landlord.</p>
          <div class="rg-trust-row">
            <span class="rg-chip"><i class="rg-dot"></i> Evidence-linked</span>
            <span class="rg-chip"><i class="rg-dot"></i> NYC building context</span>
            <span class="rg-chip"><i class="rg-dot"></i> No account required</span>
          </div>
        </section>
        """,
        unsafe_allow_html=True,
    )


def _render_status(report: FinalReport) -> None:
    complete = report.status.value == "complete"
    tone = "complete" if complete else "partial"
    title = "Review complete" if complete else "Review complete, with open items"
    detail = (
        "All supported cost and building fields were available in this review."
        if complete
        else "Unknown means the lease did not provide enough evidence—not that the amount is zero."
    )
    st.markdown(
        f"""
        <div class="rg-status {tone}">
          <div class="rg-status-icon">{'✓' if complete else 'i'}</div>
          <div><strong>{title}</strong><span>{detail}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_report(report: FinalReport, focus: str | None = None) -> None:
    st.markdown('<div class="rg-divider"></div>', unsafe_allow_html=True)
    st.markdown('<div class="rg-report-kicker">Your lease review</div>', unsafe_allow_html=True)
    st.markdown('<div class="rg-report-title">What deserves your attention</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="rg-report-subtitle">Start with the money, then work through the open questions and supporting evidence.</div>',
        unsafe_allow_html=True,
    )
    _render_status(report)

    if clause_review_unavailable(report):
        st.markdown(
            """
            <div class="rg-cost-only">
              <strong>This is a cost-only partial result.</strong>
              RentGuard recovered high-confidence amounts, but the deeper clause review did not
              finish. Retry this lease to run Semantic RAG, the Investigator, and the Critic.
            </div>
            """,
            unsafe_allow_html=True,
        )

    if any(
        event.tool == "investigate_core" and event.status == "timeout"
        for event in report.audit_events
    ):
        st.warning(
            "The independent review reached its time limit. Verified structured results "
            "and deterministic follow-up questions are shown below."
        )

    st.download_button(
        "Download full report · JSON",
        data=report.model_dump_json(indent=2),
        file_name="rentguard_report.json",
        mime="application/json",
    )

    if report.profile.clauses:
        st.subheader("Terms that deserve a closer look")
        if focus:
            st.caption(f"Prioritized for your focus: {focus}. These are review points, not legal conclusions.")
        evidence_by_id = {item.id: item for item in report.evidence}
        for index, clause in enumerate(rank_clauses(report.profile.clauses, focus)[:6]):
            with st.container(key=f"rg-clause-{index}"):
                st.markdown(
                    '<div class="rg-clause-meta">Clause to review</div>'
                    f'<div class="rg-clause-title">{escape(clause.name)}</div>',
                    unsafe_allow_html=True,
                )
                st.write(clause.summary)
                sources = [
                    f"{evidence_by_id[item_id].source_name} · {evidence_by_id[item_id].locator}"
                    for item_id in clause.evidence_ids
                    if item_id in evidence_by_id
                ]
                st.markdown(
                    f'<div class="rg-evidence-ref">Evidence: {escape(", ".join(sources) or "linked in report")}</div>',
                    unsafe_allow_html=True,
                )
    elif not clause_review_unavailable(report):
        st.info(
            "No clause concerns were extracted from this document. Review the open questions "
            "and source evidence below before signing."
        )

    if report.profile.conflicts:
        st.subheader("Conflicting terms")
        for conflict in report.profile.conflicts:
            st.warning(
                f"{conflict.field.replace('_', ' ').title()}: "
                + " versus ".join(conflict.candidates)
            )

    st.subheader("The money at a glance")
    first, second, third = st.columns(3)
    first.metric("Known monthly", money(report.costs.known_monthly_total))
    second.metric("Known over lease", money(report.costs.known_term_total))
    third.metric("Known at move-in", money(report.costs.known_move_in_cash))
    if report.costs.unknown_fees:
        unknown_names = escape(", ".join(fee.name for fee in report.costs.unknown_fees))
        st.markdown(
            f'<div class="rg-unknowns"><strong>Still unclear:</strong> {unknown_names}</div>',
            unsafe_allow_html=True,
        )

    if report.findings:
        st.subheader("What we found")
        for index, finding in enumerate(report.findings):
            with st.container(key=f"rg-finding-{index}"):
                st.markdown(
                    f'<div class="rg-finding-meta">{escape(finding.kind.replace("_", " "))}</div>',
                    unsafe_allow_html=True,
                )
                st.write(finding.claim)
                certainty = finding.certainty.value.replace("_", " ").title()
                st.markdown(
                    f'<div class="rg-evidence-ref">{certainty} certainty · Evidence: '
                    + escape(", ".join(finding.evidence_ids))
                    + "</div>",
                    unsafe_allow_html=True,
                )

    if report.building is not None:
        st.subheader("Building context")
        building = report.building
        if building.status == MatchStatus.UNAVAILABLE:
            st.markdown(
                '<div class="rg-building-note">Add a complete NYC address on your next run to check the saved HPD building snapshot.</div>',
                unsafe_allow_html=True,
            )
        else:
            one, two, three = st.columns(3)
            one.metric("Complaints", building.complaint_count if building.complaint_count is not None else "Unknown")
            two.metric("Open violations", building.open_violation_count if building.open_violation_count is not None else "Unknown")
            three.metric("Class C open", building.open_class_c_count if building.open_class_c_count is not None else "Unknown")
            snapshot = building.as_of.isoformat() if building.as_of else "date unavailable"
            st.caption(
                f"Building ID {building.building_id or 'unmatched'} · Snapshot as of {snapshot} · "
                f"Match status: {building.status.value.replace('_', ' ')}"
            )

    st.subheader("Questions worth asking")
    if report.questions:
        for index, question in enumerate(report.questions, start=1):
            st.markdown(
                f'<div class="rg-question"><div class="rg-question-num">{index}</div>'
                f'<div>{escape(question)}</div></div>',
                unsafe_allow_html=True,
            )
    else:
        st.caption("No additional questions were generated for this review.")

    st.subheader("Sources and review details")
    with st.expander("Lease evidence"):
        for evidence in report.evidence:
            st.markdown(f"**{evidence.source_name} · {evidence.locator}**")
            st.caption(evidence.id)
            st.write(evidence.text)

    with st.expander("Technical audit trail"):
        st.dataframe(
            [event.model_dump(mode="json") for event in report.audit_events],
            width="stretch",
            hide_index=True,
        )
        st.caption(
            f"Usage: {report.usage.input_tokens:,} input · "
            f"{report.usage.output_tokens:,} output · "
            f"{report.usage.embedding_tokens:,} embedding tokens"
        )

    st.markdown(
        '<div class="rg-footnote">RentGuard provides evidence-backed information, not legal advice. Confirm material questions with the landlord, a tenant advocate, or a qualified lawyer before signing.</div>',
        unsafe_allow_html=True,
    )


def _build_request(
    preset_label: str,
    concern: str,
    budget: int,
    house_number: str,
    street: str,
    borough: str,
    zip_code: str,
) -> InvestigationRequest:
    address = None
    if house_number.strip() and street.strip() and borough.strip():
        address = AddressInput(
            house_number=house_number,
            street=street,
            borough=borough,
            zip_code=zip_code or None,
        )
    return InvestigationRequest(
        preset=PRESETS[preset_label],
        address=address,
        preferences=[concern],
        budget=Decimal(budget) if budget else None,
    )


def render_app() -> None:
    st.set_page_config(
        page_title="RentGuard · Read the fine print",
        page_icon="🏠",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    _inject_theme()
    _render_header()

    with st.container(key="rg-input-card"):
        st.markdown(
            """
            <div class="rg-card-heading">
              <h3>Start with the lease</h3>
              <p>Upload a text-based PDF, or use a sample to see how the review works.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        left, right = st.columns([1.25, 1], gap="large")
        with left:
            uploaded = st.file_uploader(
                "Lease document",
                type=["pdf", "txt"],
                help="Text-based PDF or TXT, up to 200 MB.",
            )
            if uploaded is not None:
                st.caption(f"Ready to review: {uploaded.name} · processed in memory")
        with right:
            preset_label = st.selectbox(
                "Or try a sample",
                list(PRESETS),
                help="Samples are synthetic fixtures for the class demo.",
            )
            concern = st.selectbox(
                "What matters most?",
                ["Hidden fees", "Heating and repairs", "Lease terms"],
            )
            budget = st.number_input(
                "Monthly budget · optional",
                min_value=0,
                value=0,
                step=100,
                help="Used as context only; it does not change extracted lease facts.",
            )

        with st.expander("Add an NYC building address · optional"):
            first, second = st.columns(2)
            house_number = first.text_input("House number", placeholder="30-70")
            street = second.text_input("Street", placeholder="34 Street")
            third, fourth = st.columns(2)
            borough = third.text_input("Borough", placeholder="Queens")
            zip_code = fourth.text_input("ZIP code", placeholder="11103")
            st.caption("A complete address lets RentGuard match a saved HPD snapshot by building ID.")

        run_clicked = st.button("Review this lease", type="primary")
        st.markdown(
            '<div class="rg-privacy">Your upload is processed for this review. Avoid uploading documents with unnecessary personal information. RentGuard is not legal advice.</div>',
            unsafe_allow_html=True,
        )

    if run_clicked:
        request = _build_request(
            preset_label,
            concern,
            budget,
            house_number,
            street,
            borough,
            zip_code,
        )
        st.session_state.pop("rentguard_report", None)
        try:
            if uploaded is None:
                with st.spinner("Opening the sample review..."):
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
                except DocumentParseError:
                    progress.update(label="This document couldn't be read", state="error")
                    raise
                except Exception:
                    progress.update(label="We couldn't finish this review", state="error")
                    raise
                progress.update(
                    label=STAGE_LABELS[
                        "complete" if report.status.value == "complete" else "partial"
                    ],
                    state="complete",
                    expanded=False,
                )
            st.session_state["rentguard_report"] = report
            st.session_state["rentguard_focus"] = concern
        except Exception as exc:
            if not isinstance(exc, DocumentParseError):
                logger.exception("Lease review failed with %s", type(exc).__name__)
            st.error(review_error_message(exc))

    saved_report = st.session_state.get("rentguard_report")
    if saved_report is not None:
        render_report(saved_report, st.session_state.get("rentguard_focus"))
