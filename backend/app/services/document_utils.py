import io
import json
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.core.config import ROOT_DIR

UPLOADS_DIR = ROOT_DIR / "uploads"


def resolve_source_file(source_path: str) -> Path:
    """Resolve a stored source_path (relative to repo root or absolute) safely inside ROOT_DIR."""
    candidate = Path(source_path)
    if not candidate.is_absolute():
        candidate = (ROOT_DIR / candidate).resolve()
    else:
        candidate = candidate.resolve()
    root_resolved = ROOT_DIR.resolve()
    if root_resolved not in candidate.parents and candidate != root_resolved:
        raise ValueError("Source path escapes workspace root.")
    return candidate


def extract_text_paragraphs(file_path: Path) -> list[str]:
    """Extract readable non-empty paragraphs from DOCX, PDF, or plain text files."""
    if not file_path.exists():
        return [f"[File not found on disk: {file_path.name}]"]

    suffix = file_path.suffix.lower()
    if suffix == ".docx":
        doc = DocxDocument(str(file_path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
                if cells:
                    paragraphs.append(" | ".join(cells))
        return paragraphs or ["[Empty DOCX document]"]

    if suffix == ".pdf":
        reader = PdfReader(str(file_path))
        lines: list[str] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                for block in text.splitlines():
                    cleaned = block.strip()
                    if cleaned:
                        lines.append(cleaned)
            else:
                lines.append(f"[Page {idx}: no extractable text]")
        return lines or ["[Empty PDF document]"]

    try:
        raw = file_path.read_text(encoding="utf-8")
        return [line.strip() for line in raw.splitlines() if line.strip()] or ["[Empty text file]"]
    except UnicodeDecodeError:
        return [f"[Binary file: {file_path.name} ({file_path.stat().st_size} bytes)]"]


def build_clauses_from_file(file_path: Path, source_label: str) -> list[dict[str, Any]]:
    """Convert extracted paragraphs into editable structured clauses."""
    paragraphs = extract_text_paragraphs(file_path)
    clauses: list[dict[str, Any]] = []
    current_heading = f"Section 1 — {file_path.name}"
    buffer: list[str] = []
    idx = 1

    for p in paragraphs:
        is_heading = len(p) < 85 and (
            p[0].isdigit() and "." in p[:5] or p.isupper() or p.endswith(":")
        )
        if is_heading and buffer:
            clauses.append(
                {
                    "id": f"clause-{idx}",
                    "heading": current_heading,
                    "text": " ".join(buffer),
                    "source_ref": source_label,
                }
            )
            idx += 1
            current_heading = p
            buffer = []
        elif is_heading and not buffer:
            current_heading = p
        else:
            buffer.append(p)
            if len(buffer) >= 3:
                clauses.append(
                    {
                        "id": f"clause-{idx}",
                        "heading": current_heading,
                        "text": " ".join(buffer),
                        "source_ref": source_label,
                    }
                )
                idx += 1
                current_heading = f"Clause {idx}"
                buffer = []

    if buffer:
        clauses.append(
            {
                "id": f"clause-{idx}",
                "heading": current_heading,
                "text": " ".join(buffer),
                "source_ref": source_label,
            }
        )

    if not clauses:
        clauses.append(
            {
                "id": "clause-1",
                "heading": f"1. Overview — {file_path.name}",
                "text": "Document imported. Add or edit clause text here.",
                "source_ref": source_label,
            }
        )
    return clauses[:25]


def export_clauses_to_docx(title: str, clauses: list[dict[str, Any]]) -> bytes:
    """Generate a DOCX binary stream from structured clauses."""
    doc = DocxDocument()
    doc.add_heading(title, level=1)
    for clause in clauses:
        heading = str(clause.get("heading") or "Clause")
        text = str(clause.get("text") or "")
        source_ref = clause.get("source_ref")
        doc.add_heading(heading, level=2)
        doc.add_paragraph(text)
        if source_ref:
            p = doc.add_paragraph(f"Source reference: {source_ref}")
            p.italic = True
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def parse_content_json(raw: str | None) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get("clauses"), list):
            return data["clauses"]
        if isinstance(data, list):
            return data
    except json.JSONDecodeError:
        pass
    return []


def dump_content_json(clauses: list[dict[str, Any]]) -> str:
    return json.dumps({"clauses": clauses}, ensure_ascii=False)

