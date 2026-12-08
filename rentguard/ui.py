"""Streamlit presentation layer for schema-valid reports."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from html import escape
import logging
import re

import streamlit as st

from .documents import DocumentFile, DocumentParseError
from .upload_check import UploadContentError
from .fixtures import run_investigation as run_fixture_investigation
from .followup import answer_followup
from .investigation import run_investigation as run_live_investigation
from .schemas import (
    AddressInput,
    FinalReport,
    InvestigationRequest,
    LeaseClause,
    MatchStatus,
    SourceType,
)


PRESETS = {
    "Hidden fees": "hidden-fees",
    "Building history": "building-check",
    "Conflicting evidence": "evidence-conflict",
}

STAGE_LABELS = {
    "parse": "Document parser · Reading uploaded files",
    "check_upload": "Upload check · Checking for a lease or related documents",
    "extract": "Lease extraction · Extracting rent, fees, and obligations",
    "fallback": "Extraction recovery · Recovering essential lease facts",
    "calculate": "Cost calculator · Calculating supported totals",
    "housing": "HPD lookup · Checking NYC building records",
    "index": "Semantic RAG · Embedding and indexing lease evidence",
    "investigator": "Investigator agent · Reviewing concerns and hidden rules",
    "critic": "Critic agent · Checking findings against the evidence",
    "revision": "Investigator agent · Revising findings after Critic feedback",
    "finalize": "Report builder · Preparing validated findings and questions",
    "complete": "Lease review complete",
    "partial": "Lease review complete with open items",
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
h3 { font-size: 1.5rem !important; font-weight: 650 !important; margin-top: 2.5rem !important; }
h4 { font-size: 1.0625rem !important; font-weight: 650 !important; }
p, label, [data-testid="stCaptionContainer"] { line-height: 1.55; }

.rg-nav { display: flex; align-items: center; justify-content: space-between; padding: .35rem 0 1.4rem; border-bottom: 1px solid rgba(46, 62, 53, .13); }
.rg-brand { display: flex; align-items: center; gap: .7rem; color: var(--rg-ink) !important; font-weight: 750; letter-spacing: -.02em; }
.rg-brand span { color: var(--rg-ink) !important; }
.rg-mark { width: 34px; height: 34px; display: grid; place-items: center; border-radius: 11px; color: #fff; background: var(--rg-forest); font-family: Georgia, serif; font-size: .95rem; box-shadow: 0 5px 16px rgba(31, 79, 63, .18); }
.rg-nav-note { color: var(--rg-muted); font-size: .82rem; }
.rg-hero { padding: 2.35rem 0 1.35rem; max-width: 760px; }
.rg-eyebrow { color: var(--rg-forest); font-size: .76rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; margin-bottom: 1rem; }
.rg-hero h1 { font-size: clamp(2.25rem, 5vw, 3.75rem); line-height: 1.02; margin: 0 0 .75rem; max-width: 720px; }
.rg-hero p { max-width: 620px; color: #4e5b54; font-size: 1rem; margin: 0; }
.rg-trust-row { display: flex; gap: .6rem; flex-wrap: wrap; margin-top: 1rem; }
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
[data-testid="stExpander"] summary { background: #fffdf8 !important; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary *, [data-testid="stExpander"] p { color: #34423a !important; }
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
.rg-section-intro { max-width: 760px; color: var(--rg-muted); margin: -.2rem 0 1rem; }
.rg-fact-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .75rem; margin: .9rem 0 1rem; }
.rg-fact { background: var(--rg-card); border: 1px solid var(--rg-line); border-radius: 16px; padding: .95rem 1rem; }
.rg-fact-label { color: var(--rg-muted); font-size: .72rem; font-weight: 750; letter-spacing: .06em; text-transform: uppercase; }
.rg-fact-value { color: var(--rg-ink) !important; font-family: Georgia, serif; font-size: 1.45rem; margin-top: .18rem; }
.rg-fee-list { border: 1px solid var(--rg-line); border-radius: 16px; overflow: hidden; background: var(--rg-card); }
.rg-fee-row { display: grid; grid-template-columns: 1fr auto; gap: 1rem; padding: .8rem 1rem; border-bottom: 1px solid var(--rg-line); align-items: center; }
.rg-fee-row:last-child { border-bottom: 0; }
.rg-fee-name { color: var(--rg-ink) !important; font-weight: 700; }
.rg-fee-meta { color: var(--rg-muted); font-size: .8rem; }
.rg-fee-amount { color: var(--rg-ink) !important; font-weight: 750; text-align: right; }
[class*="st-key-rg-finding-"] { background: var(--rg-card); border: 1px solid var(--rg-line); border-radius: 17px; padding: 1rem 1.1rem; margin-bottom: .7rem; }
.rg-finding-meta { color: var(--rg-forest); text-transform: uppercase; letter-spacing: .09em; font-size: .7rem; font-weight: 800; }
.rg-evidence-ref { color: var(--rg-muted); font-size: .76rem; }
.rg-cost-only { margin: .8rem 0 1.2rem; padding: 1rem 1.05rem; border-radius: 15px; background: var(--rg-clay-soft); border: 1px solid #e3c2b2; color: #70412f; }
.rg-cost-only strong { display: block; color: #633825 !important; margin-bottom: .2rem; }
[class*="st-key-rg-clause-"] { background: var(--rg-card); border: 1px solid var(--rg-line); border-radius: 17px; padding: 1rem 1.1rem; margin-bottom: .7rem; box-shadow: 0 6px 18px rgba(32, 47, 39, .035); }
.rg-clause-meta { color: var(--rg-clay); text-transform: uppercase; letter-spacing: .09em; font-size: .68rem; font-weight: 800; }
.rg-clause-title { color: var(--rg-ink) !important; font-family: Georgia, serif; font-size: 1.25rem; margin: .2rem 0 .35rem; }
.rg-concern-reason { margin: .65rem 0; padding: .65rem .75rem; border-radius: 10px; background: var(--rg-clay-soft); color: #70412f; font-size: .84rem; }
.rg-summary { border-radius: 20px; padding: 1.25rem 1.35rem; margin-top: .8rem; border: 1px solid var(--rg-line); background: linear-gradient(135deg, #eef4f0, #fffaf1); }
.rg-summary-head { display: flex; justify-content: space-between; gap: 1rem; align-items: center; margin-bottom: .65rem; }
.rg-summary-title { color: var(--rg-ink) !important; font-family: Georgia, serif; font-size: 1.4rem; }
.rg-level { display: inline-flex; padding: .35rem .65rem; border-radius: 999px; font-size: .72rem; font-weight: 800; letter-spacing: .04em; }
.rg-level.lower { background: var(--rg-sage); color: var(--rg-forest-dark); }
.rg-level.moderate { background: var(--rg-gold-soft); color: #6e5726; }
.rg-level.incomplete { background: #e9e8e3; color: #454b48; }
.rg-level.high { background: var(--rg-clay-soft); color: #743d2a; }
.rg-summary p { color: #435249 !important; margin: 0; }
.rg-building-note { padding: .85rem 1rem; background: var(--rg-sage-soft); border-radius: 13px; color: #3f5449; font-size: .86rem; }
.rg-question { display: grid; grid-template-columns: 30px 1fr; gap: .65rem; align-items: start; padding: .85rem 0; border-bottom: 1px solid var(--rg-line); }
.rg-question:last-child { border-bottom: 0; }
.rg-question-num { width: 27px; height: 27px; display: grid; place-items: center; border-radius: 9px; background: var(--rg-sage); color: var(--rg-forest-dark); font-size: .75rem; font-weight: 800; }
.rg-footnote { margin-top: 3rem; padding-top: 1rem; border-top: 1px solid var(--rg-line); color: var(--rg-muted); font-size: .75rem; }
[data-testid="stChatMessage"] { background: rgba(255,253,248,.72); border: 1px solid var(--rg-line); border-radius: 16px; padding: .5rem .7rem; }
.st-key-rg-result-toolbar { margin: 1rem 0 1.6rem; padding: .85rem 1rem; border: 1px solid var(--rg-line); border-radius: 16px; background: rgba(255,253,248,.82); box-shadow: 0 7px 22px rgba(41,53,47,.05); }
.rg-result-state { color: var(--rg-forest); font-size: .7rem; font-weight: 800; letter-spacing: .09em; text-transform: uppercase; }
.rg-result-file { color: var(--rg-ink) !important; font-weight: 700; margin-top: .12rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.st-key-rg-result-toolbar .stButton > button { border-radius: 999px !important; border-color: #b8c2bc !important; background: var(--rg-card) !important; color: var(--rg-forest-dark) !important; font-weight: 700 !important; }
.st-key-rg-result-toolbar .stButton > button p { color: var(--rg-forest-dark) !important; }
.st-key-rg-chat-launcher { position: fixed; right: 1.7rem; bottom: 1.4rem; z-index: 1000; width: 214px; }
.st-key-rg-chat-launcher [data-testid="stPopover"] > button { width: 100%; min-height: 3.2rem; border: 0 !important; border-radius: 999px !important; background: var(--rg-forest) !important; color: white !important; font-weight: 800 !important; box-shadow: 0 12px 32px rgba(24,61,50,.28); }
.st-key-rg-chat-launcher [data-testid="stPopover"] > button p, .st-key-rg-chat-launcher [data-testid="stPopover"] > button span { color: white !important; }
[data-testid="stPopoverBody"] { width: min(560px, calc(100vw - 2rem)) !important; min-height: 390px; max-height: min(720px, calc(100vh - 4rem)); overflow-y: auto; border-radius: 20px !important; border: 1px solid var(--rg-line) !important; box-shadow: 0 22px 60px rgba(24,61,50,.22) !important; }
.rg-chat-welcome { padding: .2rem .1rem .7rem; }
.rg-chat-welcome strong { color: var(--rg-ink) !important; font-family: Georgia, serif; font-size: 1.4rem; display: block; margin-bottom: .25rem; }
.rg-chat-welcome span { color: var(--rg-muted); font-size: .84rem; line-height: 1.45; }
.st-key-rg-followup-form textarea { min-height: 96px !important; border-radius: 14px !important; background: var(--rg-card) !important; color: var(--rg-ink) !important; }
.st-key-rg-followup-form .stButton > button { width: 100%; border-radius: 999px !important; background: var(--rg-forest) !important; color: white !important; border-color: var(--rg-forest) !important; }
.rg-explainer { margin-top: 4.4rem; padding: 3rem 0 1rem; border-top: 1px solid var(--rg-line); }
.rg-explainer h2 { max-width: 700px; margin: 0 0 .75rem !important; }
.rg-explainer-lead { max-width: 720px; color: var(--rg-muted); margin-bottom: 1.4rem; }
.rg-explainer-grid { display: grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: .85rem; }
.rg-explainer-card { padding: 1.05rem; border: 1px solid var(--rg-line); border-radius: 16px; background: rgba(255,253,248,.58); }
.rg-explainer-card strong { color: var(--rg-ink) !important; display: block; margin-bottom: .35rem; }
.rg-explainer-card span { color: var(--rg-muted); font-size: .84rem; line-height: 1.5; }

/* One reading system across native Streamlit widgets and custom report HTML. */
[data-testid="stMain"] { font-size: 16px; }
[data-testid="stMarkdownContainer"] p, [data-testid="stWidgetLabel"] p,
[data-testid="stExpander"] summary p { font-size: 1rem !important; line-height: 1.65; }
[data-testid="stCaptionContainer"] p { font-size: .875rem !important; }
[data-testid="stAppViewContainer"] { background: var(--rg-paper); }
.rg-nav { padding-bottom: 1.2rem; }
.rg-mark { border-radius: 5px; box-shadow: none; }
.rg-hero { padding: 3rem 0 2.2rem; max-width: 850px; }
.rg-hero h1 { font-size: clamp(2.5rem, 4.4vw, 3rem) !important; line-height: 1.13; max-width: 700px; }
.rg-hero p { font-size: 1rem; max-width: 620px; }
.st-key-rg-input-card { border-radius: 12px; padding: 1.6rem; box-shadow: 0 4px 18px rgba(41,53,47,.035); }
.rg-card-heading h3 { font-size: 1.25rem !important; margin: 0 0 .4rem !important; }
.rg-card-heading p { font-size: 1rem; }
[data-testid="stFileUploaderDropzone"] { min-height: 150px; border-radius: 8px !important; }
[data-testid="stExpander"] { border-radius: 6px !important; box-shadow: none !important; }
[data-testid="stExpander"] summary { padding: .75rem 1rem; }
[data-testid="stExpander"] summary:hover { background: var(--rg-sage-soft) !important; }
[data-testid="stExpander"] summary p { font-weight: 550; }
.rg-report-title { font-size: 2rem; line-height: 1.2; }
.rg-report-subtitle, .rg-section-intro { font-size: 1rem; line-height: 1.65; }
.rg-fact-grid { gap: 0; border-top: 1px solid var(--rg-line); border-bottom: 1px solid var(--rg-line); margin: 1.2rem 0 1.6rem; }
.rg-fact { background: transparent; border: 0; border-radius: 0; padding: 1.15rem .9rem; }
.rg-fact:nth-child(-n+3) { border-bottom: 1px solid var(--rg-line); }
.rg-fact-label { font-size: .8125rem; letter-spacing: .025em; text-transform: none; font-weight: 500; }
.rg-fact-value, [data-testid="stMetricValue"] { font-family: inherit; font-size: 1.375rem !important; font-weight: 600; font-variant-numeric: tabular-nums; letter-spacing: -.02em; }
.rg-fee-list { border-radius: 6px; }
.rg-fee-row { padding: 1rem; }
.rg-fee-name { font-size: 1rem; font-weight: 550; }
.rg-fee-meta, .rg-evidence-ref { font-size: .875rem; }
.rg-status { border-radius: 6px; padding: .9rem 1rem; }
.rg-unknowns { border-radius: 4px; margin-bottom: 1rem; }
.rg-summary { border-radius: 6px; background: var(--rg-sage-soft); padding: 1.4rem; }
.rg-summary-title { font-family: inherit; font-size: 1.125rem; font-weight: 600; }
.rg-summary-head { flex-wrap: wrap; }
.rg-level { font-size: .8125rem; font-weight: 600; text-transform: none; letter-spacing: 0; }
.st-key-rg-result-toolbar { border: 0; border-bottom: 1px solid var(--rg-line); border-radius: 0; padding: 1rem 0; box-shadow: none; background: transparent; }
.rg-explainer { margin-top: 3rem; padding-top: 2rem; }
.rg-explainer h2 { font-size: 1.75rem !important; }
.rg-explainer-card { border: 0; border-radius: 0; padding: .5rem 1.5rem .5rem 0; background: transparent; }
.rg-explainer-card span { font-size: .9375rem; }
.st-key-rg-chat-launcher { width: 190px; }
.st-key-rg-chat-launcher [data-testid="stPopover"] button,
.st-key-rg-chat-launcher [data-testid="stPopoverButton"] { border-radius: 14px !important; background: var(--rg-forest-dark) !important; color: white !important; min-height: 54px; box-shadow: 0 6px 24px rgba(24,61,50,.18); }
.st-key-rg-chat-launcher button p { color: white !important; }
.rg-chat-welcome strong { font-family: inherit; font-size: 1.125rem; font-weight: 650; }
.rg-chat-welcome span { font-size: .9375rem; }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
@media (max-width: 700px) {
  .block-container { padding: .8rem 1rem 3rem; }
  .rg-nav-note { display: none; }
  .rg-hero { padding: 2.7rem 0 1.8rem; }
  .rg-hero h1 { font-size: 2.25rem !important; }
  .st-key-rg-input-card { padding: 1rem; border-radius: 19px; }
  .rg-report-title { font-size: 2.1rem; }
  .rg-fact-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .rg-fact:nth-child(-n+3) { border-bottom: 0; }
  .rg-fact:nth-child(-n+4) { border-bottom: 1px solid var(--rg-line); }
  .rg-fee-row { grid-template-columns: 1fr auto; }
  .rg-fee-meta { grid-column: 1 / -1; }
  .rg-explainer-grid { grid-template-columns: 1fr; }
  .st-key-rg-chat-launcher { right: 1rem; bottom: 1rem; width: 190px; }
}
</style>
"""


def money(value: Decimal | None) -> str:
    return "Unknown" if value is None else f"${value:,.2f}"


class AddressInputError(ValueError):
    """Actionable address validation error safe to display to the user."""


def review_error_message(error: Exception) -> str:
    """Return actionable copy without exposing unexpected service details."""
    if isinstance(error, UploadContentError):
        return str(error)
    if isinstance(error, DocumentParseError):
        detail = str(error)
        if "no extractable text" in detail or "has no extractable text" in detail:
            return (
                f"We couldn't read this document. {detail} "
                "RentGuard currently needs a searchable PDF with selectable text. "
                "Run OCR or export the lease as a searchable PDF or UTF-8 TXT, then try again."
            )
        return f"We couldn't read this document. {detail}"
    if isinstance(error, AddressInputError):
        return str(error)
    return (
        "We couldn't complete the review just now. Try again shortly, or open "
        "one of the sample reviews while the model service recovers."
    )


def clause_review_unavailable(report: FinalReport) -> bool:
    return any(
        event.tool == "semantic_index" and event.status == "skipped"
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
        rows.append({
            "name": fee.name,
            "amount": money(fee.amount),
            "timing": timing,
            "status": "Known" if fee.amount is not None else "Amount unclear",
        })
    return rows


def uploaded_document_files(uploads: list[object]) -> list[DocumentFile]:
    """Map the first upload to the lease and later files to supporting addenda."""
    return [
        DocumentFile(
            upload.name,
            upload.getvalue(),
            SourceType.LEASE if index == 0 else SourceType.ADDENDUM,
        )
        for index, upload in enumerate(uploads)
    ]


def clause_review_reason(clause: LeaseClause) -> tuple[str, str]:
    text = f"{clause.name} {clause.summary}".casefold()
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
    "Resolve key issues": "Conflicting terms or several clauses need closer attention. Ask the landlord for written clarification before signing.",
    "Clarify specific terms": "Some charges or clauses need confirmation. Read the highlighted terms and use the suggested questions to clarify them.",
    "No major flags found": "No major flags were identified in the extracted information. This does not establish that the lease is fair, lawful, or free of hidden risks.",
}


def review_assessment(report: FinalReport) -> dict[str, str]:
    """Explain coverage before attention; never equate missing evidence with safety."""
    unknown_count = len(report.costs.unknown_fees)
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
    if missing or supporting_only:
        level, tone = "Insufficient information", "incomplete"
    elif degraded:
        level, tone = "Review incomplete", "incomplete"
    elif conflict_count or close_review_count >= 2:
        level, tone = "Resolve key issues", "high"
    elif unknown_count or close_review_count or not report.costs.complete:
        level, tone = "Clarify specific terms", "moderate"
    else:
        level, tone = "No major flags found", "lower"

    parts = []
    if supporting_only:
        parts.append("Only supporting documents or excerpts were identified; the complete main lease is needed.")
    if missing:
        parts.append("Missing: " + " and ".join(missing) + ".")
    if degraded:
        parts.append("The full review did not finish; some concerns may not have been identified.")
    if unknown_count:
        parts.append(f"{unknown_count} charge(s) have an unresolved amount.")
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


def _inject_theme() -> None:
    st.markdown(_THEME, unsafe_allow_html=True)


def _render_header(*, result_mode: bool = False) -> None:
    hero = "" if result_mode else """
        <section class="rg-hero">
          <div class="rg-eyebrow">Lease review, before you sign</div>
          <h1>Know what you're signing.</h1>
          <p>Your rent, the extra costs, and the terms worth a second look. Upload your lease to get started.</p>
        </section>
    """
    st.markdown(
        f"""
        <div class="rg-nav">
          <div class="rg-brand"><div class="rg-mark">RG</div><span>RentGuard</span></div>
          <div class="rg-nav-note">Before you sign.</div>
        </div>
        {hero}
        """,
        unsafe_allow_html=True,
    )


def _render_explainer() -> None:
    st.markdown(
        """
        <section class="rg-explainer">
          <div class="rg-eyebrow">A closer look</div>
          <h2>The details matter. We'll help you read them.</h2>
          <div class="rg-explainer-grid">
            <div class="rg-explainer-card"><strong>01 / The cost of living here</strong><span>Rent is the starting point. See deposits, utilities, and additional charges together.</span></div>
            <div class="rg-explainer-card"><strong>02 / The small print</strong><span>Take a closer look at renewal terms, responsibilities, and charges that need clarification.</span></div>
            <div class="rg-explainer-card"><strong>03 / Your next question</strong><span>Ask about a specific term and follow the answer back to the document.</span></div>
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
        "All supported fields needed for this review were available."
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


def render_report(report: FinalReport) -> None:
    st.markdown('<div class="rg-report-kicker">Your lease review</div>', unsafe_allow_html=True)
    st.markdown('<div class="rg-report-title">The details of your lease</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="rg-report-subtitle">Start with the facts, review the terms that deserve attention, then use the overall assessment to plan your next questions.</div>',
        unsafe_allow_html=True,
    )
    _render_status(report)

    if any(event.tool == "check_upload" and event.status == "limited"
           for event in report.audit_events):
        st.info(
            "This is a limited review of related attachments or excerpts. "
            "Upload the complete main lease with these documents to review the agreed terms together."
        )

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

    degraded_review = next((
        event for event in report.audit_events
        if event.tool == "investigate_core" and event.status in {"timeout", "fallback"}
    ), None)
    if degraded_review is not None:
        st.warning(
            "The independent agent review did not finish, but your extracted lease facts, "
            "material clauses, supported totals, and deterministic follow-up questions are "
            "still shown below. You can retry later for the full Investigator and Critic pass."
        )

    st.download_button(
        "Download full report · JSON",
        data=report.model_dump_json(indent=2),
        file_name="rentguard_report.json",
        mime="application/json",
    )

    st.subheader("1 · Basic lease information")
    st.markdown(
        '<div class="rg-section-intro">The supported amounts and terms extracted directly from the lease. Unknown does not mean zero.</div>',
        unsafe_allow_html=True,
    )
    facts = [
        ("Monthly rent", money(report.profile.rent)),
        ("Lease term", lease_term(report.profile.term_months)),
        ("Security deposit", money(report.profile.deposit)),
        ("Known monthly subtotal", money(report.costs.known_monthly_total)),
        ("Known over lease", money(report.costs.known_term_total)),
        ("Known at move-in", money(report.costs.known_move_in_cash)),
    ]
    st.markdown(
        '<div class="rg-fact-grid">'
        + "".join(
            '<div class="rg-fact">'
            f'<div class="rg-fact-label">{escape(label)}</div>'
            f'<div class="rg-fact-value">{escape(value)}</div>'
            '</div>'
            for label, value in facts
        )
        + '</div>',
        unsafe_allow_html=True,
    )

    rows = fee_rows(report)
    if rows:
        st.markdown("#### Fees, utilities, and amenities")
        st.markdown(
            '<div class="rg-fee-list">'
            + "".join(
                '<div class="rg-fee-row">'
                f'<div><div class="rg-fee-name">{escape(row["name"])}</div>'
                f'<div class="rg-fee-meta">{escape(row["timing"])} · {escape(row["status"])}</div></div>'
                f'<div class="rg-fee-amount">{escape(row["amount"])}</div>'
                '</div>'
                for row in rows
            )
            + '</div>',
            unsafe_allow_html=True,
        )
    else:
        st.caption("No additional fee, utility, or amenity amount was extracted.")

    st.subheader("2 · Concerns and hidden rules")
    st.markdown(
        '<div class="rg-section-intro">Terms that may be costly, one-sided, unclear, or easy to miss. These are review signals—not legal conclusions.</div>',
        unsafe_allow_html=True,
    )

    if report.costs.unknown_fees:
        unknown_names = escape(", ".join(fee.name for fee in report.costs.unknown_fees))
        st.markdown(
            f'<div class="rg-unknowns"><strong>Amounts still unclear:</strong> {unknown_names}</div>',
            unsafe_allow_html=True,
        )

    if report.profile.conflicts:
        for conflict in report.profile.conflicts:
            st.warning(
                f"Conflicting {conflict.field.replace('_', ' ')}: "
                + " versus ".join(conflict.candidates)
            )

    if report.profile.clauses:
        evidence_by_id = {item.id: item for item in report.evidence}
        for index, clause in enumerate(report.profile.clauses[:8]):
            tag, reason = clause_review_reason(clause)
            sources = [
                f"{evidence_by_id[item_id].source_name} · {evidence_by_id[item_id].locator}"
                for item_id in clause.evidence_ids
                if item_id in evidence_by_id
            ]
            with st.expander(f"{tag.title()} · {clause.name}"):
                st.markdown(
                    f'<div class="rg-clause-meta">{escape(tag)}</div>',
                    unsafe_allow_html=True,
                )
                st.write(clause.summary)
                st.markdown(
                    f'<div class="rg-concern-reason"><strong>Why review it:</strong> {escape(reason)}</div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<div class="rg-evidence-ref">Evidence: {escape(", ".join(sources) or "linked in report")}</div>',
                    unsafe_allow_html=True,
                )
    elif not clause_review_unavailable(report):
        st.info(
            "No clause concerns were extracted from this document. Review the open questions "
            "and source evidence below before signing."
        )

    if report.findings:
        evidence_by_id = {item.id: item for item in report.evidence}
        for finding in report.findings:
            kind = finding.kind.replace("_", " ").title()
            title = finding.claim if len(finding.claim) <= 88 else finding.claim[:85].rstrip() + "…"
            with st.expander(f"Review note · {title}"):
                st.markdown(
                    f'<div class="rg-finding-meta">{escape(kind)}</div>',
                    unsafe_allow_html=True,
                )
                st.write(finding.claim)
                certainty = finding.certainty.value.replace("_", " ").title()
                sources = [
                    f"{evidence_by_id[item_id].source_name} · {evidence_by_id[item_id].locator}"
                    for item_id in finding.evidence_ids
                    if item_id in evidence_by_id
                ]
                st.markdown(
                    f'<div class="rg-evidence-ref">{escape(certainty)} certainty · Evidence: '
                    + escape(", ".join(sources) or "linked in report")
                    + "</div>",
                    unsafe_allow_html=True,
                )

    st.markdown("#### Questions worth asking")
    if report.questions:
        for index, question in enumerate(report.questions, start=1):
            st.markdown(
                f'<div class="rg-question"><div class="rg-question-num">{index}</div>'
                f'<div>{escape(question)}</div></div>',
                unsafe_allow_html=True,
            )
    else:
        st.caption("No additional questions were generated for this review.")

    if report.building is not None and report.building.status != MatchStatus.UNAVAILABLE:
        st.markdown("#### Building context")
        building = report.building
        if building.status == MatchStatus.NOT_FOUND:
            st.info(
                "NYC HPD did not return an exact building match for this address. "
                "Check the house number, official street name, borough, and ZIP code."
            )
        elif building.status == MatchStatus.AMBIGUOUS:
            st.info(
                "NYC HPD returned more than one building match. Refine the address before "
                "using building-history counts."
            )
        one, two, three = st.columns(3)
        one.metric("Complaints", building.complaint_count if building.complaint_count is not None else "Unknown")
        two.metric("Open violations", building.open_violation_count if building.open_violation_count is not None else "Unknown")
        three.metric("Class C open", building.open_class_c_count if building.open_class_c_count is not None else "Unknown")
        snapshot = building.as_of.isoformat() if building.as_of else "date unavailable"
        source = (
            "Live NYC Open Data"
            if (building.snapshot_id or "").startswith("live-hpd-")
            else "Verified frozen HPD snapshot"
        )
        date_label = "Checked" if source == "Live NYC Open Data" else "Snapshot as of"
        st.caption(
            f"Building ID {building.building_id or 'unmatched'} · {date_label} {snapshot} · "
            f"Match status: {building.status.value.replace('_', ' ')} · {source}"
        )
        if building.status == MatchStatus.MATCHED:
            st.caption(
                "Complaints are public reports and do not by themselves prove a violation. "
                "Open violations reflect HPD records at query time and are not a legal or "
                "safety conclusion."
            )
            if source == "Live NYC Open Data" and not building.data_complete:
                st.info(
                    "Some NYC Open Data fields were temporarily unavailable. Available live "
                    "values are shown above; unavailable values remain Unknown rather than 0."
                )

    st.subheader("3 · Overall summary")
    assessment = review_assessment(report)
    st.markdown(
        '<div class="rg-summary">'
        '<div class="rg-summary-head">'
        '<div class="rg-summary-title">Overall lease assessment</div>'
        f'<div class="rg-level {escape(assessment["tone"])}">{escape(assessment["level"])}</div>'
        '</div>'
        f'<p>{escape(assessment["meaning"])}</p>'
        f'<p>{escape(assessment["summary"])}</p>'
        '</div>',
        unsafe_allow_html=True,
    )
    with st.expander("What does this assessment mean?"):
        st.caption("Coverage labels take priority over attention labels. These are review aids, not a legal verdict or a measured risk score.")
        for label, meaning in ASSESSMENT_GUIDE.items():
            st.markdown(f"**{label}** — {meaning}")

    st.subheader("Review details")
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

def render_followup_chat(report: FinalReport) -> None:
    with st.container(key="rg-chat-launcher"):
        with st.popover("Ask RentGuard", icon=":material/chat_bubble_outline:"):
            st.markdown(
                """
                <div class="rg-chat-welcome">
                  <strong>Questions about this lease?</strong>
                  <span>Ask about a fee, clause, responsibility, or anything that still feels unclear. Answers stay grounded in the uploaded documents.</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            messages = st.session_state.setdefault("rentguard_chat", [])
            message_area = st.container()
            with st.container(key="rg-followup-form"):
                with st.form("rentguard_followup_form", clear_on_submit=True):
                    question = st.text_area(
                        "Your question",
                        placeholder="For example: Can this fee increase during the lease, and where does it say that?",
                        height=100,
                        label_visibility="collapsed",
                    )
                    submitted = st.form_submit_button("Send", use_container_width=True)

            if submitted and question.strip():
                history = list(messages)
                messages.append({"role": "user", "content": question.strip()})
                with st.spinner("Checking the lease evidence..."):
                    try:
                        answer = asyncio.run(answer_followup(
                            question,
                            report,
                            history=history,
                        ))
                    except Exception:
                        logger.exception("Lease follow-up failed")
                        answer = (
                            "I couldn't answer that question just now. The review is still "
                            "available; please try again shortly."
                        )
                messages.append({"role": "assistant", "content": answer})

            with message_area:
                if not messages:
                    with st.chat_message("assistant"):
                        st.markdown(
                            "Hi — ask me about any part of this review. I’ll answer from "
                            "the lease and supporting files you uploaded."
                        )
                for message in messages:
                    with st.chat_message(message["role"]):
                        st.markdown(message["content"])


def _build_request(preset_label: str) -> InvestigationRequest:
    return _build_request_with_address(preset_label)


def _build_request_with_address(
    preset_label: str,
    *,
    house_number: str = "",
    street: str = "",
    borough: str = "",
    zip_code: str = "",
) -> InvestigationRequest:
    house_number = house_number.strip()
    street = street.strip()
    borough = borough.strip()
    zip_code = zip_code.strip()
    parsed_full_address = _split_full_street_address(street)
    if parsed_full_address is not None:
        parsed_house, parsed_street = parsed_full_address
        if house_number and house_number.upper() != parsed_house.upper():
            raise AddressInputError(
                "The house number conflicts with the full address entered in Street. "
                "Enter the house number and street separately, or leave House number "
                "blank and enter the full street address in Street."
            )
        house_number = house_number or parsed_house
        street = parsed_street
    parts = [house_number, street, borough, zip_code]
    address = None
    if any(parts):
        if not all(parts):
            missing = [
                label for label, value in zip(
                    ["house number", "street", "borough", "ZIP code"], parts
                ) if not value
            ]
            raise AddressInputError(
                "Complete the NYC address before starting: missing "
                + ", ".join(missing)
                + ". You can also leave all address fields blank to review only the lease."
            )
        if not re.fullmatch(r"\d{5}", zip_code):
            raise AddressInputError("Enter a five-digit NYC ZIP code.")
        address = AddressInput(
            house_number=parts[0],
            street=parts[1],
            borough=parts[2],
            zip_code=parts[3],
        )
    return InvestigationRequest(
        preset=PRESETS[preset_label],
        preferences=["Review the full lease for costs, unclear obligations, and material terms."],
        address=address,
        mode="live" if address is not None else "snapshot",
    )


def _split_full_street_address(value: str) -> tuple[str, str] | None:
    """Split a pasted street address without misreading names like `34 STREET`."""
    match = re.fullmatch(r"(\d+[A-Z]?(?:-\d+[A-Z]?)?)\s+(.+)", value.strip(), re.I)
    if match is None:
        return None
    remainder = match.group(2).strip()
    bare_suffixes = {
        "ST", "STREET", "AVE", "AVENUE", "RD", "ROAD", "BLVD", "BOULEVARD",
        "DR", "DRIVE", "LN", "LANE", "PL", "PLACE", "CT", "COURT", "PKWY",
        "PARKWAY", "TER", "TERRACE", "WAY",
    }
    if remainder.upper() in bare_suffixes:
        return None
    return match.group(1), remainder


def _render_result_toolbar() -> None:
    source_name = st.session_state.get("rentguard_source_name", "Reviewed lease")
    with st.container(key="rg-result-toolbar"):
        info, action = st.columns([4, 1.25], vertical_alignment="center")
        with info:
            st.markdown(
                '<div class="rg-result-state">Analysis complete</div>'
                f'<div class="rg-result-file">{escape(source_name)}</div>',
                unsafe_allow_html=True,
            )
        with action:
            if st.button("Review another lease", use_container_width=True):
                for key in (
                    "rentguard_report",
                    "rentguard_chat",
                    "rentguard_source_name",
                    "lease_uploader",
                    "lease_sample",
                ):
                    st.session_state.pop(key, None)
                st.rerun()


def render_app() -> None:
    st.set_page_config(
        page_title="RentGuard · Read the fine print",
        page_icon="🏠",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    _inject_theme()
    saved_report = st.session_state.get("rentguard_report")
    _render_header(result_mode=saved_report is not None)

    if saved_report is not None:
        _render_result_toolbar()
        render_report(saved_report)
        render_followup_chat(saved_report)
        _render_explainer()
        return

    with st.container(key="rg-input-card"):
        st.markdown(
            """
            <div class="rg-card-heading">
              <h3>Start with the lease</h3>
              <p>Upload the lease and any supporting addenda, or use a sample to see how the review works.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        left, right = st.columns([1.25, 1], gap="large")
        with left:
            uploaded = st.file_uploader(
                "Lease and supporting documents",
                type=["pdf", "txt"],
                accept_multiple_files=True,
                help="Upload the primary lease first, followed by up to three addenda or supporting files. Text-based PDF or TXT, up to 20 MB each.",
                key="lease_uploader",
            )
            if uploaded:
                names = ", ".join(item.name for item in uploaded)
                st.caption(
                    f"{len(uploaded)} document{'s' if len(uploaded) != 1 else ''} ready: "
                    f"{names} · first file treated as the primary lease"
                )
        with right:
            preset_label = st.selectbox(
                "Or use a sample",
                list(PRESETS),
                help="Samples are synthetic fixtures for the class demo.",
                disabled=bool(uploaded),
                key="lease_sample",
            )
            if uploaded:
                st.caption("All uploaded documents will be reviewed together; the sample is not used.")
            else:
                st.caption(
                    "Samples demonstrate hidden fees, building history, or conflicting lease evidence."
                )

        with st.expander("Include NYC building history · optional"):
            st.caption(
                "Add the exact building address to check live NYC HPD complaints and "
                "open violations. Enter the house number and street separately, or paste "
                "the full street address in the Street field. Apartment number is not needed."
            )
            one, two, three, four = st.columns([.7, 1.5, 1, .8])
            with one:
                house_number = st.text_input(
                    "House number", placeholder="30-70", disabled=not uploaded
                )
            with two:
                street = st.text_input(
                    "Street name or full address", placeholder="34 STREET", disabled=not uploaded
                )
            with three:
                borough = st.selectbox(
                    "Borough",
                    ["", "Manhattan", "Bronx", "Brooklyn", "Queens", "Staten Island"],
                    disabled=not uploaded,
                )
            with four:
                zip_code = st.text_input(
                    "ZIP code", placeholder="11103", max_chars=5,
                    disabled=not uploaded,
                )
        run_clicked = st.button("Start lease review", type="primary")
        st.markdown(
            '<div class="rg-privacy">Your upload is processed for this review. Avoid uploading documents with unnecessary personal information. RentGuard is not legal advice.</div>',
            unsafe_allow_html=True,
        )

    if run_clicked:
        st.session_state.pop("rentguard_report", None)
        st.session_state.pop("rentguard_chat", None)
        try:
            request = _build_request_with_address(
                preset_label,
                house_number=house_number,
                street=street,
                borough=borough,
                zip_code=zip_code,
            )
            if not uploaded:
                progress = st.status("Opening the sample review", expanded=True)
                progress.write("✓ Loading the synthetic lease scenario")
                with st.spinner("Validating the saved report..."):
                    report = asyncio.run(run_fixture_investigation(request))
                progress.write("✓ Validating evidence links and calculated totals")
                progress.update(label="Sample lease review ready", state="complete", expanded=True)
                source_name = f"{preset_label} · sample review"
            else:
                progress = st.status("Starting the lease review", expanded=True)
                current_stage: str | None = None
                step_number = 0

                def update_stage(stage: str) -> None:
                    nonlocal current_stage, step_number
                    if stage.startswith("tool:"):
                        tool_labels = {
                            "tool:retrieve": "Semantic RAG · Searching relevant lease and policy evidence",
                            "tool:housing": "HPD tool · Reading the building records collected for this review",
                        }
                        progress.write(f"↳ {tool_labels.get(stage, stage)}")
                        return
                    if stage in {"complete", "partial"}:
                        return
                    if current_stage is not None and current_stage != stage:
                        progress.write(f"✓ {STAGE_LABELS.get(current_stage, current_stage)}")
                    if current_stage != stage:
                        step_number += 1
                        current_stage = stage
                    progress.update(
                        label=f"Step {step_number} · {STAGE_LABELS.get(stage, stage)}",
                        state="running",
                        expanded=True,
                    )

                try:
                    report = asyncio.run(run_live_investigation(
                        request,
                        uploaded_document_files(uploaded),
                        stage_callback=update_stage,
                    ))
                except UploadContentError:
                    progress.update(label="Please check your uploaded documents", state="error")
                    raise
                except DocumentParseError:
                    progress.update(label="This document couldn't be read", state="error")
                    raise
                except Exception:
                    progress.update(label="We couldn't finish this review", state="error")
                    raise
                if current_stage is not None:
                    progress.write(f"✓ {STAGE_LABELS.get(current_stage, current_stage)}")
                progress.update(
                    label=STAGE_LABELS[
                        "complete" if report.status.value == "complete" else "partial"
                    ],
                    state="complete",
                    expanded=True,
                )
                source_name = " · ".join(item.name for item in uploaded)
            st.session_state["rentguard_report"] = report
            st.session_state["rentguard_source_name"] = source_name
            st.rerun()
        except Exception as exc:
            if not isinstance(exc, DocumentParseError):
                logger.exception("Lease review failed with %s", type(exc).__name__)
            st.error(review_error_message(exc))

    _render_explainer()
