from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from pypdf import PdfReader

_STYLE_TO_DOCX = {
    "title": "Title",
    "heading": "Heading 2",
    "bullet": "List Bullet",
    "number": "List Number",
    "paragraph": "Normal",
}

_DATE_PATTERN = re.compile(
    r"\b(?:"
    r"\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}"
    r"|(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}"
    r"|\d{4}-\d{2}-\d{2}"
    r")\b",
    re.IGNORECASE,
)

_INR_PATTERN = re.compile(r"\bINR\s*([\d,]+(?:\.\d{1,2})?)\b", re.IGNORECASE)

_NOTICE_PATTERN = re.compile(
    r"\b([1-9]\d*\s+(?:(?:calendar|business|working)\s+)?(?:days?|months?|weeks?))\b",
    re.IGNORECASE,
)

_NOTICE_UNDECIDED_HINTS = (
    "no notice period",
    "undecided",
    "not been agreed",
    "no notice-period",
    "obtain the actual notice period",
    "सूचना की अवधि अभी तय नहीं हुई",
)


def _classify_docx_style(style_name: str | None) -> str:
    """Normalize a python-docx paragraph style name into a canonical block style."""
    name = (style_name or "").strip().lower()
    if name == "title":
        return "title"
    if "heading" in name or name == "subtitle":
        return "heading"
    if "bullet" in name:
        return "bullet"
    if "number" in name:
        return "number"
    return "paragraph"


def _extract_runs(para: Any) -> list[dict[str, Any]]:
    """Extract non-empty formatted runs from a python-docx paragraph."""
    runs: list[dict[str, Any]] = []
    for r in para.runs:
        if r.text:
            runs.append(
                {
                    "text": r.text,
                    "bold": bool(r.bold),
                    "italic": bool(r.italic),
                }
            )
    if not runs and para.text:
        runs.append({"text": para.text, "bold": False, "italic": False})
    return runs


def extract_rich_blocks(file_path: Path) -> list[dict[str, Any]]:
    """Extract structured blocks (style, text, runs, and page for PDF) from DOCX, PDF, or text files."""
    if not file_path.exists():
        msg = f"[File not found on disk: {file_path.name}]"
        return [{"id": "block-1", "style": "paragraph", "text": msg, "runs": [{"text": msg, "bold": False, "italic": False}]}]

    suffix = file_path.suffix.lower()
    blocks: list[dict[str, Any]] = []
    block_idx = 1

    if suffix == ".docx":
        doc = DocxDocument(str(file_path))
        for para in doc.paragraphs:
            text = (para.text or "").strip()
            if not text:
                continue
            blocks.append(
                {
                    "id": f"block-{block_idx}",
                    "style": _classify_docx_style(para.style.name if para.style else None),
                    "text": text,
                    "runs": _extract_runs(para),
                }
            )
            block_idx += 1

        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
                if not cells:
                    continue
                row_text = " | ".join(cells)
                blocks.append(
                    {
                        "id": f"block-{block_idx}",
                        "style": "paragraph",
                        "text": row_text,
                        "runs": [{"text": row_text, "bold": False, "italic": False}],
                    }
                )
                block_idx += 1

        return blocks or [
            {
                "id": "block-1",
                "style": "paragraph",
                "text": "[Empty DOCX document]",
                "runs": [{"text": "[Empty DOCX document]", "bold": False, "italic": False}],
            }
        ]

    if suffix == ".pdf":
        reader = PdfReader(str(file_path))
        for page_num, page in enumerate(reader.pages, start=1):
            raw = (page.extract_text() or "").strip()
            if not raw:
                msg = f"[Page {page_num}: no extractable text]"
                blocks.append(
                    {
                        "id": f"block-{block_idx}",
                        "style": "paragraph",
                        "text": msg,
                        "page": page_num,
                        "runs": [{"text": msg, "bold": False, "italic": False}],
                    }
                )
                block_idx += 1
                continue

            for line in raw.splitlines():
                cleaned = line.strip()
                if not cleaned:
                    continue
                blocks.append(
                    {
                        "id": f"block-{block_idx}",
                        "style": "paragraph",
                        "text": cleaned,
                        "page": page_num,
                        "runs": [{"text": cleaned, "bold": False, "italic": False}],
                    }
                )
                block_idx += 1

        return blocks or [
            {
                "id": "block-1",
                "style": "paragraph",
                "text": "[Empty PDF document]",
                "page": 1,
                "runs": [{"text": "[Empty PDF document]", "bold": False, "italic": False}],
            }
        ]

    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        msg = f"[Binary file: {file_path.name} ({file_path.stat().st_size} bytes)]"
        return [{"id": "block-1", "style": "paragraph", "text": msg, "runs": [{"text": msg, "bold": False, "italic": False}]}]

    for line in raw_text.splitlines():
        cleaned = line.strip()
        if not cleaned:
            continue
        style = "paragraph"
        text = cleaned
        if suffix == ".md":
            if cleaned.startswith("# "):
                style = "title"
                text = cleaned[2:].strip()
            elif cleaned.startswith(("## ", "### ", "#### ")):
                style = "heading"
                text = cleaned.lstrip("#").strip()
            elif cleaned.startswith(("- ", "* ")):
                style = "bullet"
                text = cleaned[2:].strip()
            elif re.match(r"^\d+\.\s+", cleaned):
                style = "number"
                text = re.sub(r"^\d+\.\s+", "", cleaned)

        blocks.append(
            {
                "id": f"block-{block_idx}",
                "style": style,
                "text": text,
                "runs": [{"text": text, "bold": False, "italic": False}],
            }
        )
        block_idx += 1

    return blocks or [
        {
            "id": "block-1",
            "style": "paragraph",
            "text": "[Empty text file]",
            "runs": [{"text": "[Empty text file]", "bold": False, "italic": False}],
        }
    ]


def _make_clause(
    idx: int,
    heading: str,
    body_blocks: list[dict[str, Any]],
    source_label: str,
    clause_style: str = "paragraph",
) -> dict[str, Any]:
    """Build a ClauseItem-compatible dict from a heading and its child blocks."""
    structured_blocks = [
        {
            "style": b["style"],
            "text": b["text"],
            "runs": b.get("runs", []),
        }
        for b in body_blocks
    ]
    text = "\n".join(b["text"] for b in body_blocks)
    runs: list[dict[str, Any]] = []
    for b in body_blocks:
        runs.extend(b.get("runs", []))

    return {
        "id": f"clause-{idx}",
        "heading": heading,
        "text": text,
        "source_ref": source_label,
        "style": clause_style,
        "runs": runs,
        "blocks": structured_blocks,
    }


def _looks_like_text_heading(text: str) -> bool:
    """Heuristic heading check for plain-text and PDF lines."""
    if len(text) >= 85:
        return False
    if text[0].isdigit() and "." in text[:5]:
        return True
    if text.isupper() and len(text) > 3:
        return True
    if text.endswith(":"):
        return True
    if len(text.split()) <= 6 and not text.endswith((".", "!", "?", "।")):
        return True
    return False


def build_clauses_from_rich_file(file_path: Path, source_label: str) -> list[dict[str, Any]]:
    """Convert DOCX, PDF, or text files into full, untruncated ClauseItem-compatible dicts."""
    blocks = extract_rich_blocks(file_path)
    suffix = file_path.suffix.lower()
    clauses: list[dict[str, Any]] = []

    if suffix == ".docx":
        current_heading: str | None = None
        current_style = "paragraph"
        buffer: list[dict[str, Any]] = []
        idx = 1

        for block in blocks:
            if block["style"] in ("title", "heading"):
                if current_heading is not None or buffer:
                    heading_to_use = current_heading or f"Section {idx} — {file_path.name}"
                    clauses.append(_make_clause(idx, heading_to_use, buffer, source_label, current_style))
                    idx += 1
                    buffer = []
                current_heading = block["text"]
                current_style = block["style"]
            else:
                buffer.append(block)

        if current_heading is not None or buffer:
            heading_to_use = current_heading or f"Section {idx} — {file_path.name}"
            clauses.append(_make_clause(idx, heading_to_use, buffer, source_label, current_style))
    else:
        current_heading = f"Section 1 — {file_path.name}"
        current_style = "paragraph"
        buffer = []
        idx = 1

        for block in blocks:
            is_heading = block["style"] in ("title", "heading") or (
                block["style"] == "paragraph" and _looks_like_text_heading(block["text"])
            )
            if is_heading and buffer:
                clauses.append(_make_clause(idx, current_heading, buffer, source_label, current_style))
                idx += 1
                current_heading = block["text"]
                current_style = block["style"] if block["style"] in ("title", "heading") else "heading"
                buffer = []
            elif is_heading and not buffer:
                current_heading = block["text"]
                current_style = block["style"] if block["style"] in ("title", "heading") else "heading"
            else:
                buffer.append(block)

        if buffer:
            clauses.append(_make_clause(idx, current_heading, buffer, source_label, current_style))

    if not clauses:
        clauses.append(
            {
                "id": "clause-1",
                "heading": f"1. Overview — {file_path.name}",
                "text": "Document imported. Add or edit clause text here.",
                "source_ref": source_label,
                "style": "paragraph",
                "runs": [],
                "blocks": [],
            }
        )
    return clauses


def _add_runs_to_paragraph(paragraph: Any, runs: list[dict[str, Any]], fallback_text: str) -> None:
    """Append formatted runs (or fallback plain text) to a python-docx paragraph."""
    if runs:
        for r in runs:
            text = str(r.get("text", ""))
            if not text:
                continue
            run = paragraph.add_run(text)
            run.bold = bool(r.get("bold", False))
            run.italic = bool(r.get("italic", False))
    elif fallback_text:
        paragraph.add_run(fallback_text)


def export_rich_clauses_to_docx(title: str, clauses: list[dict[str, Any]]) -> bytes:
    """Render structured clauses with headings, lists, bold/italic runs, and UTF-8 text into DOCX bytes."""
    doc = DocxDocument()
    doc.add_heading(title, level=1)

    for clause in clauses:
        heading = str(clause.get("heading") or "").strip()
        blocks = clause.get("blocks") or []
        source_ref = clause.get("source_ref")

        if blocks:
            first_block = blocks[0]
            first_is_same_heading = (
                first_block.get("style") in ("title", "heading")
                and str(first_block.get("text") or "").strip() == heading
            )
            if heading and not first_is_same_heading:
                doc.add_heading(heading, level=2)

            for block in blocks:
                block_style = str(block.get("style") or "paragraph").lower()
                docx_style = _STYLE_TO_DOCX.get(block_style, "Normal")
                p = doc.add_paragraph(style=docx_style)
                _add_runs_to_paragraph(p, block.get("runs") or [], str(block.get("text") or ""))
        else:
            if heading:
                doc.add_heading(heading, level=2)
            text = str(clause.get("text") or "")
            p = doc.add_paragraph(style="Normal")
            _add_runs_to_paragraph(p, clause.get("runs") or [], text)

        if source_ref:
            src_p = doc.add_paragraph()
            src_run = src_p.add_run(f"Source reference: {source_ref}")
            src_run.italic = True

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _split_sentences(text: str) -> list[str]:
    """Split text into clean sentences while preserving clause context."""
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []
    parts = re.split(r"(?<=[.!?।])\s+|\n+", normalized)
    return [p.strip() for p in parts if p and p.strip()]


def _read_doc_sentences(file_path: Path) -> list[str]:
    """Extract sentences from a source document via extract_rich_blocks."""
    blocks = extract_rich_blocks(file_path)
    sentences: list[str] = []
    # Rejoin PDF lines into paragraphs by joining consecutive non-empty blocks if needed,
    # while keeping DOCX paragraphs intact.
    if file_path.suffix.lower() == ".pdf":
        joined = " ".join(b["text"] for b in blocks if b.get("text"))
        sentences.extend(_split_sentences(joined))
    else:
        for b in blocks:
            sentences.extend(_split_sentences(b.get("text", "")))
    return sentences


def _unique_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _apply_correction(fact: dict[str, Any], correction: dict[str, Any] | None) -> dict[str, Any]:
    if not correction:
        return fact
    fact["correction_value"] = correction.get("correction_value")
    fact["correction_note"] = correction.get("correction_note")
    fact["corrected_by_name"] = correction.get("corrected_by_name")
    fact["is_partner_approved"] = bool(correction.get("is_partner_approved", False))
    return fact


def extract_case_facts_structured(
    docs_with_paths: list[tuple[str, str, int, Path]],
    clauses: list[dict[str, Any]],
    corrections: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract effective date, liability cap, and notice period facts with exact source links."""
    date_values: list[str] = []
    date_links: list[dict[str, Any]] = []

    cap_values: list[str] = []
    cap_links: list[dict[str, Any]] = []

    notice_values: list[str] = []
    notice_links: list[dict[str, Any]] = []

    seen_links: set[tuple[str, str, int, str]] = set()

    def _add_link(
        target: list[dict[str, Any]],
        key: str,
        doc_id: str,
        version_num: int,
        label: str,
        sentence: str,
    ) -> None:
        sig = (key, doc_id, version_num, sentence)
        if sig in seen_links:
            return
        seen_links.add(sig)
        target.append(
            {
                "document_id": doc_id,
                "version_number": version_num,
                "label": label,
                "sentence": sentence,
            }
        )

    for doc_id, doc_label, version_num, file_path in docs_with_paths:
        label = f"{doc_label} (v{version_num})"
        sentences = _read_doc_sentences(file_path)

        for sentence in sentences:
            lower = sentence.lower()

            # Effective date: only match dates in effective-date sentences
            if "effective" in lower or "takes effect" in lower:
                for match in _DATE_PATTERN.finditer(sentence):
                    val = re.sub(r"\s+", " ", match.group(0)).strip()
                    date_values.append(val)
                    _add_link(date_links, "effective_date", doc_id, version_num, label, sentence)

            # Liability cap: match INR monetary caps
            for match in _INR_PATTERN.finditer(sentence):
                val = f"INR {match.group(1)}"
                cap_values.append(val)
                _add_link(cap_links, "liability_cap", doc_id, version_num, label, sentence)

            # Notice period: match actual positive day/month/week counts in notice sentences
            if "notice" in lower or "सूचना की अवधि" in sentence:
                matched_notice = False
                for match in _NOTICE_PATTERN.finditer(sentence):
                    val = re.sub(r"\s+", " ", match.group(1)).strip()
                    notice_values.append(val)
                    _add_link(notice_links, "notice_period", doc_id, version_num, label, sentence)
                    matched_notice = True

                if not matched_notice and any(hint in lower or hint in sentence for hint in _NOTICE_UNDECIDED_HINTS):
                    _add_link(notice_links, "notice_period", doc_id, version_num, label, sentence)

    # Also scan current editor clauses if no source documents yielded a value
    for clause in clauses:
        clause_text = f"{clause.get('heading', '')}. {clause.get('text', '')}"
        for sentence in _split_sentences(clause_text):
            lower = sentence.lower()
            if ("effective" in lower or "takes effect" in lower) and not date_values:
                for match in _DATE_PATTERN.finditer(sentence):
                    date_values.append(re.sub(r"\s+", " ", match.group(0)).strip())
            if not cap_values:
                for match in _INR_PATTERN.finditer(sentence):
                    cap_values.append(f"INR {match.group(1)}")
            if ("notice" in lower or "सूचना की अवधि" in sentence) and not notice_values:
                for match in _NOTICE_PATTERN.finditer(sentence):
                    notice_values.append(re.sub(r"\s+", " ", match.group(1)).strip())

    distinct_dates = _unique_preserve_order(date_values)
    distinct_caps = _unique_preserve_order(cap_values)
    distinct_notices = _unique_preserve_order(notice_values)

    if len(distinct_dates) > 1:
        date_found = " / ".join(distinct_dates)
        date_status = "Different values — needs review"
    elif len(distinct_dates) == 1:
        date_found = distinct_dates[0]
        date_status = "Verified in source"
    else:
        date_found = "Unknown"
        date_status = "Unknown — needs review"

    if len(distinct_caps) > 1:
        cap_found = " / ".join(distinct_caps)
        cap_status = "Different values — needs review"
    elif len(distinct_caps) == 1:
        cap_found = distinct_caps[0]
        cap_status = "Verified in source"
    else:
        cap_found = "Unknown"
        cap_status = "Unknown — needs review"

    if len(distinct_notices) > 1:
        notice_found = " / ".join(distinct_notices)
        notice_status = "Different values — needs review"
    elif len(distinct_notices) == 1:
        notice_found = distinct_notices[0]
        notice_status = "Verified in source"
    else:
        notice_found = "Unknown"
        notice_status = "Unknown — needs review"

    date_sources = ", ".join(_unique_preserve_order([lnk["label"] for lnk in date_links])) or "Case workspace"
    cap_sources = ", ".join(_unique_preserve_order([lnk["label"] for lnk in cap_links])) or "Case workspace"
    notice_sources = ", ".join(_unique_preserve_order([lnk["label"] for lnk in notice_links])) or "Case workspace"

    facts = [
        _apply_correction(
            {
                "detail_key": "effective_date",
                "detail": "Effective date",
                "value_found": date_found,
                "source": date_sources,
                "status": date_status,
                "correction_value": None,
                "correction_note": None,
                "corrected_by_name": None,
                "is_partner_approved": False,
                "source_links": date_links,
            },
            corrections.get("effective_date"),
        ),
        _apply_correction(
            {
                "detail_key": "liability_cap",
                "detail": "Liability cap",
                "value_found": cap_found,
                "source": cap_sources,
                "status": cap_status,
                "correction_value": None,
                "correction_note": None,
                "corrected_by_name": None,
                "is_partner_approved": False,
                "source_links": cap_links,
            },
            corrections.get("liability_cap"),
        ),
        _apply_correction(
            {
                "detail_key": "notice_period",
                "detail": "Notice period",
                "value_found": notice_found,
                "source": notice_sources,
                "status": notice_status,
                "correction_value": None,
                "correction_note": None,
                "corrected_by_name": None,
                "is_partner_approved": False,
                "source_links": notice_links,
            },
            corrections.get("notice_period"),
        ),
    ]
    return facts
