from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4
from xml.sax.saxutils import escape

from app.config.settings import exports_dir
from app.utils.observability import add_trace_outputs, trace_block
from app.utils.text_cleanup import polish_markdown

logger = logging.getLogger(__name__)

EXPORTS_DIR = exports_dir()
MARKDOWN_DIR = EXPORTS_DIR / "markdown"
PDF_DIR = EXPORTS_DIR / "pdf"
DOCX_DIR = EXPORTS_DIR / "docx"
EXPORT_RECORDS_JSON = EXPORTS_DIR / "export_records.json"
MAX_EXPORT_CHARS = 250_000
ExportFormat = Literal["markdown", "pdf", "docx"]
BRAND_NAME = "ProjectX AI Studio"
BRAND_TAGLINE = "Research. Write. Ground. Export."


@dataclass
class ExportRecord:
    export_id: str
    format: ExportFormat
    filename: str
    file_path: str
    title: str
    created_at: str
    content_length: int
    source_message_id: str | None = None
    route_type: str | None = None
    user_id: str | None = None
    status: str = "created"
    error: str | None = None


def _timestamp() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _display_timestamp() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")


def _ensure_dirs() -> None:
    MARKDOWN_DIR.mkdir(parents=True, exist_ok=True)
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    DOCX_DIR.mkdir(parents=True, exist_ok=True)


def _safe_title(title: str | None, content: str) -> str:
    if title and title.strip():
        cleaned_title = _plain_markdown(title).strip()
        if cleaned_title and not _looks_like_list_item(cleaned_title):
            return cleaned_title[:160]
    match = re.search(r"(?m)^#\s+(.+)$", content)
    if match:
        return _plain_markdown(match.group(1)).strip()[:160]
    first_line = _first_meaningful_line(content)
    if first_line:
        return _plain_markdown(first_line).strip()[:160]
    return "ProjectX Export"


def _first_meaningful_line(markdown: str) -> str:
    for raw_line in markdown.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if re.fullmatch(r"-{3,}", line):
            continue
        if _looks_like_list_item(line):
            continue
        return line
    return ""


def _looks_like_list_item(text: str) -> bool:
    return bool(re.match(r"^\s*(?:[-*]|\d+[.)])\s+", text or ""))


def _normalize_title_for_compare(text: str) -> str:
    normalized = _plain_markdown(text)
    normalized = re.sub(r"^#{1,6}\s+", "", normalized).strip()
    normalized = re.sub(r"^[\"'`*_]+|[\"'`*_]+$", "", normalized).strip()
    normalized = re.sub(r"[\s:;,.!?-]+$", "", normalized)
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized.lower())
    return re.sub(r"\s+", " ", normalized).strip()


def _titles_match(title: str, line: str) -> bool:
    normalized_title = _normalize_title_for_compare(title)
    normalized_line = _normalize_title_for_compare(line)
    if not normalized_title or not normalized_line:
        return False
    if normalized_title == normalized_line:
        return True
    return SequenceMatcher(None, normalized_title, normalized_line).ratio() >= 0.9


def _strip_duplicate_title_from_body(content: str, title: str) -> str:
    lines = content.splitlines()
    for index, raw_line in enumerate(lines):
        if not raw_line.strip():
            continue
        if _titles_match(title, raw_line):
            remaining = lines[:index] + lines[index + 1 :]
            while remaining and not remaining[0].strip():
                remaining.pop(0)
            return "\n".join(remaining).strip() + "\n"
        break
    return content


def _normalize_ordered_lists(markdown: str) -> str:
    normalized_lines: list[str] = []
    counters: dict[int, int] = {}

    for line in markdown.splitlines():
        match = re.match(r"^(\s*)(\d+)[.)]\s+(.+)$", line)
        if not match:
            normalized_lines.append(line)
            stripped = line.strip()
            if re.match(r"^#{1,6}\s+", stripped) or re.fullmatch(r"-{3,}|\*{3,}|_{3,}", stripped):
                counters.clear()
            continue

        indent, _number, item_text = match.groups()
        level = len(indent.replace("\t", "    "))
        counters = {key: value for key, value in counters.items() if key <= level}
        counters[level] = counters.get(level, 0) + 1
        normalized_lines.append(f"{indent}{counters[level]}. {item_text}")

    return "\n".join(normalized_lines).strip() + "\n"


def _prepare_export_body(content: str, title: str) -> str:
    body = _strip_duplicate_title_from_body(content, title)
    return _normalize_ordered_lists(body)


def _normalize_heading_text(text: str) -> str:
    normalized = _plain_markdown(text).lower()
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


def _first_markdown_heading(markdown: str) -> tuple[int, str] | None:
    for raw_line in markdown.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", line)
        if match:
            return len(match.group(1)), _plain_markdown(match.group(2))
    return None


def _has_equivalent_h1(markdown: str, title: str) -> bool:
    first_heading = _first_markdown_heading(markdown)
    if not first_heading:
        return False
    level, heading_text = first_heading
    return level == 1 and _normalize_heading_text(heading_text) == _normalize_heading_text(title)


def _safe_filename(title: str, suffix: str) -> str:
    stem = title.lower().strip()
    stem = re.sub(r"[^a-z0-9]+", "_", stem)
    stem = re.sub(r"_+", "_", stem).strip("_") or "projectx_export"
    stem = stem[:80].strip("_") or "projectx_export"
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M")
    return f"{stem}_{stamp}.{suffix}"


def _document_type(metadata: dict[str, Any] | None) -> str:
    metadata = metadata or {}
    explicit = str(metadata.get("document_type") or "").strip()
    if explicit:
        return explicit[:80]
    route_type = str(metadata.get("route_type") or "").strip().lower()
    if route_type == "rag":
        return "PDF-grounded summary"
    if route_type == "blog":
        return "AI-generated research brief"
    if route_type == "refinement":
        return "Refined content"
    return "AI-generated report"


def _score_text(score: Any) -> str | None:
    try:
        value = float(score)
    except (TypeError, ValueError):
        return None
    if value.is_integer():
        return f"{int(value)}/10"
    return f"{value:.1f}/10"


def _evaluation_metadata(metadata: dict[str, Any] | None) -> dict | None:
    evaluation = (metadata or {}).get("evaluation")
    return evaluation if isinstance(evaluation, dict) else None


def _evaluation_summary_lines(metadata: dict[str, Any] | None) -> list[tuple[str, str]]:
    evaluation = _evaluation_metadata(metadata)
    if not evaluation:
        return []
    scores = evaluation.get("scores") if isinstance(evaluation.get("scores"), dict) else {}
    rows: list[tuple[str, str]] = []
    for key, label in (
        ("overall", "Overall"),
        ("grounding", "Grounding"),
        ("citation_quality", "Citation quality"),
        ("instruction_following", "Instruction following"),
    ):
        text = _score_text(scores.get(key))
        if text:
            rows.append((label, text))
    if evaluation.get("passed") is not None:
        rows.append(("Status", "Passed" if evaluation.get("passed") else "Needs review"))
    flags = evaluation.get("flags") if isinstance(evaluation.get("flags"), list) else []
    rows.append(("Flags", ", ".join(str(flag).replace("_", " ") for flag in flags if flag) or "None"))
    return rows


def _metadata_rows(metadata: dict[str, Any] | None) -> list[tuple[str, str]]:
    metadata = metadata or {}
    rows = [
        ("Generated by", BRAND_NAME),
        ("Generated", _display_timestamp()),
        ("Document type", _document_type(metadata)),
    ]
    source_count = metadata.get("sources_count")
    if source_count is None:
        source_count = metadata.get("source_count")
    try:
        source_count_int = int(source_count)
    except (TypeError, ValueError):
        source_count_int = 0
    if source_count_int > 0:
        rows.append(("Sources", str(source_count_int)))
    evaluation = _evaluation_metadata(metadata)
    if evaluation:
        overall = _score_text((evaluation.get("scores") or {}).get("overall") if isinstance(evaluation.get("scores"), dict) else None)
        status = "Passed" if evaluation.get("passed") else "Needs review"
        rows.append(("Evaluation", f"{overall or 'Evaluated'} - {status}"))
    return rows


def _pdf_text(text: Any) -> str:
    return escape(str(text or ""))


def _records_payload() -> dict:
    if not EXPORT_RECORDS_JSON.exists():
        return {"version": 1, "exports": []}
    try:
        payload = json.loads(EXPORT_RECORDS_JSON.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Could not read export records: %s", exc)
        backup = EXPORT_RECORDS_JSON.with_suffix(f".corrupt-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}.json")
        try:
            EXPORT_RECORDS_JSON.replace(backup)
        except Exception:
            logger.warning("Could not move corrupt export records file.", exc_info=True)
        return {"version": 1, "exports": []}
    if isinstance(payload, dict) and isinstance(payload.get("exports"), list):
        return payload
    return {"version": 1, "exports": []}


def _save_record(record: ExportRecord) -> None:
    _ensure_dirs()
    payload = _records_payload()
    records = [item for item in payload.get("exports", []) if item.get("export_id") != record.export_id]
    records.append(asdict(record))
    tmp_path = EXPORT_RECORDS_JSON.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps({"version": 1, "exports": records, "saved_at": _timestamp()}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp_path.replace(EXPORT_RECORDS_JSON)


def list_exports(limit: int = 50) -> list[dict]:
    payload = _records_payload()
    records = payload.get("exports", [])
    return list(reversed(records[-limit:]))


def _metadata_header(title: str, metadata: dict[str, Any] | None) -> str:
    lines = [
        "---",
        f"title: {title}",
        f"created_at: {_timestamp()}",
        "generated_by: ProjectX",
    ]
    if metadata:
        for key in ("message_id", "route_type", "conversation_title"):
            value = metadata.get(key)
            if value:
                lines.append(f"{key}: {str(value)[:120]}")
    lines.append("---")
    return "\n".join(lines) + "\n\n"


def _clean_export_content(content: str) -> str:
    return polish_markdown(content, remove_generic_sources=True).strip() + "\n"


def _iter_markdown_blocks(markdown: str):
    table_buffer: list[str] = []
    paragraph: list[str] = []

    def flush_paragraph():
        nonlocal paragraph
        if paragraph:
            yield ("paragraph", " ".join(paragraph).strip())
            paragraph = []

    def flush_table():
        nonlocal table_buffer
        if table_buffer:
            yield ("table", table_buffer)
            table_buffer = []

    for raw_line in markdown.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            yield from flush_paragraph()
            yield from flush_table()
            continue
        if "|" in line and line.strip().startswith("|"):
            yield from flush_paragraph()
            table_buffer.append(line)
            continue
        yield from flush_table()
        if match := re.match(r"^(#{1,6})\s+(.+)$", line):
            yield from flush_paragraph()
            yield ("heading", (len(match.group(1)), _plain_markdown(match.group(2))))
        elif match := re.match(r"^\s*[-*]\s+(.+)$", line):
            yield from flush_paragraph()
            yield ("bullet", _plain_markdown(match.group(1)))
        elif match := re.match(r"^\s*(\d+)[.)]\s+(.+)$", line):
            yield from flush_paragraph()
            number, text = match.groups()
            yield ("number", (int(number), _plain_markdown(text)))
        elif match := re.match(r"^!\[([^\]]*)\]\(([^)]+)\)", line):
            yield from flush_paragraph()
            alt, src = match.groups()
            yield ("image", f"Image: {alt or src}")
        else:
            paragraph.append(_plain_markdown(line))

    yield from flush_paragraph()
    yield from flush_table()


def _plain_markdown(text: str) -> str:
    text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r"Image: \1 (\2)", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    text = re.sub(r"[*_`]+", "", text)
    return text.strip()


def _markdown_table_rows(lines: list[str]) -> list[list[str]]:
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in lines]
    rows = [row for row in rows if not all(re.fullmatch(r":?-{3,}:?", cell or "") for cell in row)]
    if not rows:
        return []
    max_cols = max(len(row) for row in rows)
    return [row + [""] * (max_cols - len(row)) for row in rows]


def export_markdown(content: str, title: str | None = None, metadata: dict[str, Any] | None = None) -> ExportRecord:
    cleaned = _clean_export_content(content)
    resolved_title = _safe_title(title, cleaned)
    export_id = f"exp_{uuid4().hex}"
    filename = _safe_filename(resolved_title, "md")
    path = MARKDOWN_DIR / f"{export_id}.md"
    with trace_block("projectx.export.markdown", metadata={"export_id": export_id, "content_length": len(cleaned)}) as run:
        _ensure_dirs()
        path.write_text(_metadata_header(resolved_title, metadata) + cleaned, encoding="utf-8")
        record = ExportRecord(
            export_id=export_id,
            format="markdown",
            filename=filename,
            file_path=str(path),
            title=resolved_title,
            created_at=_timestamp(),
            content_length=len(cleaned),
            source_message_id=(metadata or {}).get("message_id"),
            route_type=(metadata or {}).get("route_type"),
            user_id=(metadata or {}).get("user_id"),
        )
        _save_record(record)
        add_trace_outputs(run, filename=filename, success=True)
        return record


def export_pdf(content: str, title: str | None = None, metadata: dict[str, Any] | None = None) -> ExportRecord:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as exc:
        raise RuntimeError("PDF export requires reportlab. Install backend requirements.") from exc

    cleaned = _clean_export_content(content)
    resolved_title = _safe_title(title, cleaned)
    body = _prepare_export_body(cleaned, resolved_title)
    export_id = f"exp_{uuid4().hex}"
    filename = _safe_filename(resolved_title, "pdf")
    path = PDF_DIR / f"{export_id}.pdf"
    with trace_block("projectx.export.pdf", metadata={"export_id": export_id, "content_length": len(body)}) as run:
        _ensure_dirs()
        styles = getSampleStyleSheet()
        brand_color = colors.HexColor("#f59e0b")
        muted_color = colors.HexColor("#666666")
        border_color = colors.HexColor("#d9d9d9")
        styles.add(ParagraphStyle(
            name="ProjectXBrand",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=12,
            textColor=brand_color,
            spaceAfter=2,
        ))
        styles.add(ParagraphStyle(
            name="ProjectXTagline",
            parent=styles["Normal"],
            fontSize=8,
            leading=10,
            textColor=muted_color,
            spaceAfter=14,
        ))
        styles.add(ParagraphStyle(
            name="ProjectXTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=27,
            alignment=0,
            spaceAfter=14,
        ))
        styles.add(ParagraphStyle(
            name="ProjectXBody",
            parent=styles["BodyText"],
            fontSize=10.5,
            leading=15,
            spaceAfter=7,
        ))
        styles.add(ParagraphStyle(
            name="ProjectXNumber",
            parent=styles["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=15,
            leftIndent=14,
            firstLineIndent=-14,
            spaceBefore=4,
            spaceAfter=4,
        ))
        styles.add(ParagraphStyle(
            name="ProjectXBullet",
            parent=styles["BodyText"],
            fontSize=10.5,
            leading=15,
        ))
        styles["Heading1"].fontSize = 16
        styles["Heading1"].leading = 20
        styles["Heading1"].spaceBefore = 12
        styles["Heading1"].spaceAfter = 8
        styles["Heading2"].fontSize = 13
        styles["Heading2"].leading = 17
        styles["Heading2"].spaceBefore = 10
        styles["Heading2"].spaceAfter = 6
        styles["Heading3"].fontSize = 11.5
        styles["Heading3"].leading = 15
        styles["Heading3"].spaceBefore = 8
        styles["Heading3"].spaceAfter = 5

        def draw_footer(canvas, doc):
            canvas.saveState()
            canvas.setStrokeColor(border_color)
            canvas.setLineWidth(0.4)
            canvas.line(doc.leftMargin, 0.55 * inch, letter[0] - doc.rightMargin, 0.55 * inch)
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(muted_color)
            canvas.drawString(doc.leftMargin, 0.38 * inch, f"Generated by {BRAND_NAME}")
            canvas.drawRightString(letter[0] - doc.rightMargin, 0.38 * inch, f"Page {doc.page}")
            canvas.restoreState()

        story = []
        story.append(Paragraph(BRAND_NAME, styles["ProjectXBrand"]))
        story.append(Paragraph(BRAND_TAGLINE, styles["ProjectXTagline"]))
        if not _has_equivalent_h1(body, resolved_title):
            story.extend([Paragraph(_pdf_text(resolved_title), styles["ProjectXTitle"]), Spacer(1, 4)])

        metadata_table = Table(
            [[Paragraph(f"<b>{_pdf_text(label)}</b>", styles["ProjectXBody"]), Paragraph(_pdf_text(value), styles["ProjectXBody"])] for label, value in _metadata_rows(metadata)],
            colWidths=[1.35 * inch, 4.55 * inch],
            hAlign="LEFT",
        )
        metadata_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f7f7f7")),
            ("BOX", (0, 0), (-1, -1), 0.4, border_color),
            ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#eeeeee")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.extend([metadata_table, Spacer(1, 18)])
        bullet_items = []

        def flush_lists():
            nonlocal bullet_items
            if bullet_items:
                story.append(ListFlowable(bullet_items, bulletType="bullet"))
                story.append(Spacer(1, 8))
                bullet_items = []

        for kind, value in _iter_markdown_blocks(body):
            if kind != "bullet":
                flush_lists()
            if kind == "heading":
                level, text = value
                style = styles["Heading1"] if level == 1 else styles["Heading2"] if level == 2 else styles["Heading3"]
                story.append(Paragraph(_pdf_text(text), style))
            elif kind == "paragraph":
                story.append(Paragraph(_pdf_text(value), styles["ProjectXBody"]))
                story.append(Spacer(1, 6))
            elif kind == "bullet":
                bullet_items.append(ListItem(Paragraph(_pdf_text(value), styles["ProjectXBullet"])))
            elif kind == "number":
                number, text = value
                story.append(Paragraph(f"{number}. {_pdf_text(text)}", styles["ProjectXNumber"]))
                story.append(Spacer(1, 4))
            elif kind == "image":
                story.append(Paragraph(_pdf_text(value), styles["Italic"]))
            elif kind == "table":
                rows = _markdown_table_rows(value)
                if rows:
                    table = Table([[Paragraph(_pdf_text(cell), styles["ProjectXBody"]) for cell in row] for row in rows], hAlign="LEFT")
                    table.setStyle(TableStyle([
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
                        ("GRID", (0, 0), (-1, -1), 0.25, border_color),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 5),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ]))
                    story.append(table)
                    story.append(Spacer(1, 8))
        flush_lists()
        evaluation_rows = _evaluation_summary_lines(metadata)
        if evaluation_rows:
            story.append(Spacer(1, 10))
            story.append(Paragraph("Quality Evaluation", styles["Heading2"]))
            evaluation_table = Table(
                [[Paragraph(f"<b>{_pdf_text(label)}</b>", styles["ProjectXBody"]), Paragraph(_pdf_text(value), styles["ProjectXBody"])] for label, value in evaluation_rows],
                colWidths=[1.6 * inch, 4.3 * inch],
                hAlign="LEFT",
            )
            evaluation_table.setStyle(TableStyle([
                ("BOX", (0, 0), (-1, -1), 0.4, border_color),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#eeeeee")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f7f7f7")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(evaluation_table)

        SimpleDocTemplate(
            str(path),
            pagesize=letter,
            title=resolved_title,
            leftMargin=0.75 * inch,
            rightMargin=0.75 * inch,
            topMargin=0.78 * inch,
            bottomMargin=0.78 * inch,
        ).build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
        record = ExportRecord(
            export_id=export_id,
            format="pdf",
            filename=filename,
            file_path=str(path),
            title=resolved_title,
            created_at=_timestamp(),
            content_length=len(body),
            source_message_id=(metadata or {}).get("message_id"),
            route_type=(metadata or {}).get("route_type"),
            user_id=(metadata or {}).get("user_id"),
        )
        _save_record(record)
        add_trace_outputs(run, filename=filename, success=True)
        return record


def export_docx(content: str, title: str | None = None, metadata: dict[str, Any] | None = None) -> ExportRecord:
    try:
        from docx import Document
        from docx.shared import Inches, Pt, RGBColor
    except ImportError as exc:
        raise RuntimeError("DOCX export requires python-docx. Install backend requirements.") from exc

    cleaned = _clean_export_content(content)
    resolved_title = _safe_title(title, cleaned)
    body = _prepare_export_body(cleaned, resolved_title)
    export_id = f"exp_{uuid4().hex}"
    filename = _safe_filename(resolved_title, "docx")
    path = DOCX_DIR / f"{export_id}.docx"
    with trace_block("projectx.export.docx", metadata={"export_id": export_id, "content_length": len(body)}) as run:
        _ensure_dirs()
        doc = Document()
        section = doc.sections[0]
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)
        styles = doc.styles
        styles["Normal"].font.name = "Calibri"
        styles["Normal"].font.size = Pt(10.5)
        styles["Normal"].paragraph_format.space_after = Pt(7)
        styles["Heading 1"].font.size = Pt(16)
        styles["Heading 1"].font.bold = True
        styles["Heading 1"].paragraph_format.space_before = Pt(12)
        styles["Heading 1"].paragraph_format.space_after = Pt(7)
        styles["Heading 2"].font.size = Pt(13)
        styles["Heading 2"].font.bold = True
        styles["Heading 2"].paragraph_format.space_before = Pt(10)
        styles["Heading 2"].paragraph_format.space_after = Pt(6)
        styles["Heading 3"].font.size = Pt(11.5)
        styles["Heading 3"].font.bold = True
        styles["Heading 3"].paragraph_format.space_before = Pt(8)
        styles["Heading 3"].paragraph_format.space_after = Pt(5)

        footer = section.footer.paragraphs[0]
        footer.text = f"Generated by {BRAND_NAME}"
        footer.style = styles["Footer"]

        brand = doc.add_paragraph()
        brand_run = brand.add_run(BRAND_NAME)
        brand_run.bold = True
        brand_run.font.size = Pt(10)
        brand_run.font.color.rgb = RGBColor(245, 158, 11)
        tagline = doc.add_paragraph(BRAND_TAGLINE)
        tagline.runs[0].font.size = Pt(8)
        tagline.runs[0].font.color.rgb = RGBColor(102, 102, 102)

        if not _has_equivalent_h1(body, resolved_title):
            doc.add_heading(resolved_title, level=0)
        meta_table = doc.add_table(rows=0, cols=2)
        meta_table.style = "Table Grid"
        for label, value in _metadata_rows(metadata):
            row = meta_table.add_row().cells
            row[0].text = label
            row[1].text = value
            for paragraph in row[0].paragraphs:
                for run in paragraph.runs:
                    run.bold = True
        doc.add_paragraph()

        for kind, value in _iter_markdown_blocks(body):
            if kind == "heading":
                level, text = value
                doc.add_heading(text, level=min(max(level, 1), 3))
            elif kind == "paragraph":
                doc.add_paragraph(value)
            elif kind == "bullet":
                doc.add_paragraph(value, style="List Bullet")
            elif kind == "number":
                number, text = value
                doc.add_paragraph(f"{number}. {text}")
            elif kind == "image":
                doc.add_paragraph(value)
            elif kind == "table":
                rows = _markdown_table_rows(value)
                if rows:
                    table = doc.add_table(rows=0, cols=max(len(row) for row in rows))
                    table.style = "Table Grid"
                    for row in rows:
                        cells = table.add_row().cells
                        for index, cell in enumerate(row):
                            cells[index].text = cell
        evaluation_rows = _evaluation_summary_lines(metadata)
        if evaluation_rows:
            doc.add_paragraph()
            doc.add_heading("Quality Evaluation", level=2)
            eval_table = doc.add_table(rows=0, cols=2)
            eval_table.style = "Table Grid"
            for label, value in evaluation_rows:
                row = eval_table.add_row().cells
                row[0].text = label
                row[1].text = value
                for paragraph in row[0].paragraphs:
                    for run in paragraph.runs:
                        run.bold = True
        doc.save(path)
        record = ExportRecord(
            export_id=export_id,
            format="docx",
            filename=filename,
            file_path=str(path),
            title=resolved_title,
            created_at=_timestamp(),
            content_length=len(body),
            source_message_id=(metadata or {}).get("message_id"),
            route_type=(metadata or {}).get("route_type"),
            user_id=(metadata or {}).get("user_id"),
        )
        _save_record(record)
        add_trace_outputs(run, filename=filename, success=True)
        return record


def create_export(
    content: str,
    export_format: ExportFormat,
    title: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> ExportRecord:
    if export_format not in {"markdown", "pdf", "docx"}:
        raise ValueError("Unsupported export format.")
    if not content or not content.strip():
        raise ValueError("Export content cannot be empty.")
    if len(content) > MAX_EXPORT_CHARS:
        raise ValueError("Export content is too large.")
    with trace_block(
        "projectx.export.create",
        metadata={
            "format": export_format,
            "content_length": len(content),
            "route_type": (metadata or {}).get("route_type"),
            "user_id": (metadata or {}).get("user_id"),
        },
    ) as run:
        if export_format == "markdown":
            record = export_markdown(content, title=title, metadata=metadata)
        elif export_format == "pdf":
            record = export_pdf(content, title=title, metadata=metadata)
        else:
            record = export_docx(content, title=title, metadata=metadata)
        add_trace_outputs(run, export_id=record.export_id, filename=record.filename, success=True)
        logger.info("Created export export_id=%s format=%s path=%s", record.export_id, record.format, record.file_path)
        return record


def get_export_file(export_id: str) -> ExportRecord | None:
    if not re.fullmatch(r"exp_[a-f0-9]{32}", export_id or ""):
        return None
    for item in _records_payload().get("exports", []):
        if item.get("export_id") == export_id:
            try:
                record = ExportRecord(**item)
            except TypeError:
                return None
            path = Path(record.file_path).resolve()
            if EXPORTS_DIR.resolve() not in path.parents:
                logger.warning("Rejected export outside storage dir export_id=%s", export_id)
                return None
            if not path.exists():
                return None
            return record
    return None


def cleanup_old_exports() -> None:
    # Placeholder for a future retention policy.
    return None
