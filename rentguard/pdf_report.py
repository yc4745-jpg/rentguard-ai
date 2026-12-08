"""Detailed, fully expanded, in-memory PDF export of an existing report.

No model calls, external assets, or document uploads are needed for export.
"""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from io import BytesIO
from pathlib import Path
import re

import reportlab
import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    CondPageBreak, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from .report_view import (
    ASSESSMENT_GUIDE, clause_review_reason, clause_review_unavailable,
    lease_term, money, review_assessment, fee_rows,
)
from .schemas import FinalReport, MatchStatus


FOREST = colors.HexColor("#234f42")
INK = colors.HexColor("#26352f")
MUTED = colors.HexColor("#61716a")
PALE = colors.HexColor("#eef3ef")
LINE = colors.HexColor("#d4ddd6")


def _fonts() -> None:
    # These TrueType fonts ship with ReportLab, including in the Linux container.
    root = Path(reportlab.__file__).parent / "fonts"
    if "RGBody" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("RGBody", str(root / "Vera.ttf")))
        pdfmetrics.registerFont(TTFont("RGBold", str(root / "VeraBd.ttf")))
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"))
        assets = Path(__file__).parent / "assets" / "fonts"
        pdfmetrics.registerFont(TTFont("RGUnicode", str(assets / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("RGBengali", str(assets / "NotoSansBengali-Regular.ttf")))
        pdfmetrics.registerFont(TTFont("RGArabic", str(assets / "NotoSansArabic-Regular.ttf")))


def _text(value: object) -> str:
    value = str(value).replace("\u2011", "-").replace("\u2013", "-").replace("\u2014", " - ")
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value)
    value = re.sub(
        r"[\u0590-\u08ff][\u0590-\u08ff\s،؛؟()]*",
        lambda match: get_display(arabic_reshaper.reshape(match.group())), value,
    )
    escaped = escape(value).replace("\n", "<br/>")
    cmap = pdfmetrics.getFont("RGBody").face.charToGlyph

    def font_for(ch):
        code = ord(ch)
        if 0x0600 <= code <= 0x08FF or 0xFB50 <= code <= 0xFDFF or 0xFE70 <= code <= 0xFEFF:
            return "RGArabic"
        if 0xAC00 <= code <= 0xD7AF:
            return "HYSMyeongJo-Medium"
        if 0x2E80 <= code <= 0x9FFF or 0xF900 <= code <= 0xFAFF or 0xFF00 <= code <= 0xFFEF:
            return "STSong-Light"
        if 0x0980 <= code <= 0x09FF or code == 0x0964:
            return "RGBengali"
        return "RGUnicode" if code > 127 and code not in cmap else None

    # Group fallback spans without ever interpreting document text as markup.
    result, run, font = [], [], None
    for ch in escaped:
        next_font = font_for(ch)
        if next_font != font:
            if run:
                content = "".join(run)
                result.append(f'<font name="{font}">{content}</font>' if font else content)
            run, font = [], next_font
        run.append(ch)
    if run:
        content = "".join(run)
        result.append(f'<font name="{font}">{content}</font>' if font else content)
    return "".join(result)


def build_report_pdf(report: FinalReport, *, generated_at: datetime | None = None) -> bytes:
    """Render all report fields, source text and audit events, with no UI truncation."""
    _fonts()
    stream = BytesIO()
    doc = SimpleDocTemplate(
        stream, pagesize=letter, rightMargin=48, leftMargin=48,
        topMargin=54, bottomMargin=48, title="RentGuard - Detailed lease review",
        author="RentGuard", pageCompression=1,
    )
    base = getSampleStyleSheet()
    styles = {
        "body": ParagraphStyle("RGBodyStyle", fontName="RGBody", fontSize=9.2,
                               leading=14, textColor=INK, spaceAfter=7, splitLongWords=True),
        "small": ParagraphStyle("RGSmall", fontName="RGBody", fontSize=8,
                                leading=11.5, textColor=MUTED, spaceAfter=6, splitLongWords=True),
        "title": ParagraphStyle("RGTitle", parent=base["Title"], fontName="RGBold",
                                fontSize=25, leading=30, textColor=FOREST,
                                alignment=TA_LEFT, spaceAfter=9),
        "h1": ParagraphStyle("RGH1", fontName="RGBold", fontSize=15, leading=20,
                             textColor=FOREST, spaceBefore=17, spaceAfter=9, keepWithNext=True),
        "h2": ParagraphStyle("RGH2", fontName="RGBold", fontSize=10.5, leading=15,
                             textColor=INK, spaceBefore=10, spaceAfter=6, keepWithNext=True),
    }
    styles["source"] = ParagraphStyle("RGSource", parent=styles["body"], spaceAfter=0)
    cjk_styles = {
        name: ParagraphStyle("CJK" + name, parent=style, shaping=False, wordWrap="CJK")
        for name, style in styles.items()
    }
    story = []
    sources = {item.id: (index, item) for index, item in enumerate(report.evidence, 1)}

    def p(value: object, style: str = "body") -> None:
        cjk = bool(re.search(r"[\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef]", str(value)))
        story.append(Paragraph(_text(value), (cjk_styles if cjk else styles)[style]))

    def refs(ids: list[str]) -> None:
        if not ids:
            p("Evidence: no specific source linked.", "small")
            return
        links = []
        for item_id in ids:
            if item_id in sources:
                number, item = sources[item_id]
                label = f"[E{number:03}] {item.source_name}, {item.locator}"
                links.append(f'<link href="#e{number}" color="#234f42">{_text(label)}</link>')
            else:
                links.append(_text(f"Unresolved source: {item_id}"))
        story.append(Paragraph("Evidence: " + "; ".join(links), styles["small"]))

    def table(rows: list[tuple[str, str]]) -> None:
        cells = [[Paragraph(_text(a), styles["small"]), Paragraph(_text(b), styles["body"])]
                 for a, b in rows]
        tab = Table(cells, colWidths=[170, 346], hAlign="LEFT")
        tab.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BACKGROUND", (0, 0), (-1, -1), PALE),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.white),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(tab)
        story.append(Spacer(1, 7))

    stamp = generated_at or datetime.now(timezone.utc)
    p("RENTGUARD / BEFORE YOU SIGN", "small")
    p("Your detailed lease review", "title")
    p("All review sections are expanded. This report reproduces the existing analysis; exporting does not run another model review.")
    p(f"Exported {stamp.isoformat(timespec='seconds')} | Review status: {report.status.value}", "small")
    files = list(dict.fromkeys(item.source_name for item in report.evidence
                              if item.source_type.value != "hpd"))
    p("Documents reviewed: " + ("; ".join(files) or "No document sources recorded."), "small")
    assessment = review_assessment(report)
    p(assessment["level"], "h2")
    p(assessment["meaning"])
    p(assessment["summary"])
    if report.property_state not in {None, "NY"}:
        p(f"Jurisdiction: the lease identifies {report.property_state}. NYC HPD records do not apply. This report describes document terms and costs, not their enforceability under local law.")
    if report.references_attachments:
        p("The lease references attachments or riders. Confirm that all were provided, including fee and move-out schedules.")
    if clause_review_unavailable(report):
        p("Partial result: full clause extraction did not finish. Some later review steps may have run, but clauses and conflicts may be missing. Check the audit trail and retry for a full review.")
    p("Unknown does not mean zero. This is an evidence-based review aid, not legal advice or a determination that the lease is fair or lawful.", "small")

    p("1 / Basic lease information", "h1")
    table([
        ("Monthly rent", money(report.profile.rent)),
        ("Lease term", lease_term(report.profile.term_months)),
        ("Security deposit", money(report.profile.deposit)),
        ("Known monthly subtotal", money(report.costs.known_monthly_total)),
        ("Known over initial term", money(report.costs.known_term_total)),
        ("Known at move-in", money(report.costs.known_move_in_cash)),
        ("Cost calculation complete", "Yes" if report.costs.complete else "No - some costs or timing remain unresolved"),
    ])
    refs(list(dict.fromkeys(report.profile.rent_evidence_ids + report.profile.deposit_evidence_ids + report.costs.evidence_ids)))
    for label, value in [
        ("Rent due at move-in", report.profile.rent_due_at_move_in),
        ("Deposit due at move-in", report.profile.deposit_due_at_move_in),
        ("Monthly schedule fixed throughout term", report.profile.fixed_monthly_throughout_term),
    ]:
        p(f"{label}: {'Unknown' if value is None else 'Yes' if value else 'No'}", "small")
    p("Fees, utilities and amenities", "h2")
    p("Baseline costs include confirmed required charges, including required fees payable later in the initial term. Potential penalties, unselected options and unclassified charges are excluded. Refundable deposits are not non-refundable spending.")
    if not report.profile.fees:
        p("No additional fees were extracted. This does not establish that none apply.")
    rows = fee_rows(report)
    for group in ("Required charges", "Refundable deposits", "Possible charges and penalties", "Applicability to confirm"):
        grouped = [row for row in rows if row["group"] == group]
        if not grouped:
            continue
        p(group, "h2")
        if group == "Possible charges and penalties":
            p("Not included in baseline totals. No triggering event or optional service is assumed. These amounts are not summed because their triggers and frequency differ.")
        for row in grouped:
            p(f'{row["name"]}: {row["amount"]}', "h2")
            p(f'{row["status"]}. {row["timing"]}.')
            if row["condition"]:
                p(row["condition"])
            refs(list(dict.fromkeys(item_id for fee in report.profile.fees
                                   if fee.name == row["name"] for item_id in fee.evidence_ids)))
    for label, partial in [
        ("Monthly subtotal", report.costs.monthly_is_partial),
        ("Lease-term total", report.costs.term_is_partial),
        ("Move-in cash", report.costs.move_in_is_partial),
    ]:
        p(f"{label}: {'partial - not a complete cost' if partial else 'no partial-cost flag recorded'}.", "small")
    if report.costs.unknown_fees:
        p("Unresolved cost items", "h2")
        for fee in report.costs.unknown_fees:
            p(f"{fee.name}: {money(fee.amount)} ({fee.category.value.replace('_', ' ')})")
            refs(fee.evidence_ids)
    if report.costs.assumptions:
        p("Calculation assumptions", "h2")
        for item in report.costs.assumptions:
            p(item)

    p("2 / Concerns and hidden rules", "h1")
    p("These are terms to review, not conclusions that a clause is unfair or unlawful.")
    for index, clause in enumerate(report.profile.clauses, 1):
        tag, reason = clause_review_reason(clause)
        p(f"{index}. {clause.name} / {tag.title()}", "h2")
        p(clause.summary)
        p("Why review it: " + reason)
        refs(clause.evidence_ids)
    if not report.profile.clauses:
        p("No clause concerns were extracted. An incomplete review or missing source information can leave concerns unidentified.")
    for conflict in report.profile.conflicts:
        p("Conflicting " + conflict.field.replace("_", " "), "h2")
        for candidate in conflict.candidates:
            p("Stated value: " + candidate)
        refs(conflict.evidence_ids)
    if report.profile.unknown_fields:
        p("Missing or unresolved fields", "h2")
        for field in report.profile.unknown_fields:
            p(field.replace("_", " "))
    for index, finding in enumerate(report.findings, 1):
        p(f"Review note {index} / {finding.kind.replace('_', ' ')}", "h2")
        p(finding.claim)
        p("Recorded certainty: " + finding.certainty.value.replace("_", " "), "small")
        refs(finding.evidence_ids)

    p("3 / Questions worth asking", "h1")
    for index, question in enumerate(report.questions, 1):
        p(f"{index}. {question}")
    if not report.questions:
        p("No additional questions were recorded for this review.")

    p("4 / Building history", "h1")
    building = report.building
    if building is None or building.status == MatchStatus.UNAVAILABLE:
        p("Building history was not available for this review. No conclusion about the building's condition can be drawn from absent records.")
    else:
        if building.address:
            a = building.address
            p(f"{a.house_number} {a.street}, {a.borough} {a.zip_code or ''}", "h2")
        live = (building.snapshot_id or "").startswith("live-hpd-")
        table([
            ("Match status", building.status.value.replace("_", " ")),
            ("Building ID", building.building_id or "Unmatched"),
            ("Source", "Live NYC Open Data" if live else "Frozen HPD snapshot"),
            ("Checked / snapshot date", str(building.as_of or "Unknown")),
            ("Complaint window starts", str(building.window_start or "Unknown")),
            ("Complaints", str(building.complaint_count) if building.complaint_count is not None else "Unknown"),
            ("Open violations", str(building.open_violation_count) if building.open_violation_count is not None else "Unknown"),
            ("Class C open violations", str(building.open_class_c_count) if building.open_class_c_count is not None else "Unknown"),
            ("HPD data complete", "Yes" if building.data_complete else "No"),
        ])
        for name, count in building.category_counts.items():
            p(f"{name}: {count}")
        refs(building.evidence_ids)
        p("Complaints are public reports, not proof of a violation. Open violations reflect recorded HPD data at the stated date, not a legal or safety verdict.")
        if building.status != MatchStatus.MATCHED:
            p("No unique building match was established. Confirm the address before relying on building counts.")
        if not building.data_complete:
            p("Some HPD information is unavailable. Missing values remain Unknown, not zero.")

    p("5 / Overall assessment", "h1")
    p(assessment["level"], "h2")
    p(assessment["meaning"])
    p(assessment["summary"])
    p("How to read the assessment", "h2")
    p("Coverage labels take priority over attention labels. These labels are not measured risk probabilities.")
    for label, meaning in ASSESSMENT_GUIDE.items():
        p(label, "h2")
        p(meaning)

    story.append(PageBreak())
    p("Appendix A / Full source evidence", "h1")
    p("The following is the parsed evidence used by this review, not a reproduction of the original PDF layout. References above link to these entries. Text is included in full, including any retrieved chunks recorded in the report.")
    for index, item in enumerate(report.evidence, 1):
        story.append(Paragraph(f'<a name="e{index}"/>' + _text(
            f"[E{index:03}] {item.source_name} / {item.locator}"), styles["h2"]))
        p(f"ID: {item.id} | Type: {item.source_type.value} | Source date: {item.as_of or 'not recorded'}", "small")
        if item.url:
            p("Source URL: " + str(item.url), "small")
        # Separate source lines let script-specific shaping and CJK wrapping work
        # without mixing CID and TrueType fonts in the same shaping operation.
        for line in item.text.splitlines():
            if line:
                p(line, "source")
            else:
                story.append(Spacer(1, 7))

    story.append(CondPageBreak(480))
    p("Appendix B / Review steps and usage", "h1")
    p("Audit events are shown in their recorded order. A fallback or skipped step must not be read as a successful full agent review.")
    for index, event in enumerate(report.audit_events, 1):
        p(f"{index}. {event.tool} / {event.status} / {event.duration_ms / 1000:.3f} s", "h2")
        if event.detail:
            p(event.detail)
    if not report.audit_events:
        p("No audit events were recorded.")
    u = report.usage
    table([
        ("Generation model", u.model or "Not recorded"),
        ("Input tokens", f"{u.input_tokens:,}"),
        ("Cached input tokens", f"{u.cached_input_tokens:,}"),
        ("Output tokens", f"{u.output_tokens:,}"),
        ("Embedding tokens", f"{u.embedding_tokens:,}"),
        ("Model requests attempted", str(u.model_calls_attempted)),
        ("Usage accounting", "Incomplete - some calls did not return usage" if u.usage_incomplete else "Returned usage only; not a billing invoice"),
    ])
    p("Usage reflects the recorded review, not a billing invoice. PDF export itself makes no model calls. The report contains uploaded document text; share it only with intended recipients.", "small")

    def page_chrome(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.line(48, 757, 564, 757)
        canvas.setFont("RGBold", 8)
        canvas.setFillColor(FOREST)
        canvas.drawString(48, 766, "RENTGUARD")
        canvas.setFont("RGBody", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(564, 766, "DETAILED LEASE REVIEW")
        canvas.drawString(48, 28, "For review and clarification. Not legal advice.")
        canvas.drawRightString(564, 28, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=page_chrome, onLaterPages=page_chrome)
    return stream.getvalue()
