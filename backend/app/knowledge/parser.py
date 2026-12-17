"""Document extraction and semantic chunking for PDF, DOCX, TXT, and Markdown."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.models.schemas import DocumentType, SourceTier

HEADING_PATTERN = re.compile(
    r"^(?:[A-Z][A-Z0-9\s/&,-]{2,40}|#{1,4}\s+.+|(?:Experience|Projects|Skills|Education|Summary|Work History|Responsibilities|Requirements|Qualifications|Certifications|Achievements)\b.*)$"
)


def extract_text_from_file(file_path: Path) -> str:
    """Extract clean plain text from PDF, DOCX, TXT, or Markdown files."""
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(file_path))
        pages = []
        for page in reader.pages:
            txt = page.extract_text() or ""
            if txt.strip():
                pages.append(txt.strip())
        return "\n\n".join(pages)

    if suffix == ".docx":
        doc = DocxDocument(str(file_path))
        parts = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        return "\n".join(parts)

    raw = file_path.read_bytes()
    for enc in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def chunk_document(
    text: str,
    doc_type: DocumentType,
    max_chars: int = 600,
    overlap_chars: int = 90,
) -> list[dict[str, str]]:
    """Split extracted document text into section-aware overlapping chunks."""
    cleaned = re.sub(r"\r\n?", "\n", text).strip()
    if not cleaned:
        return []

    source_tier = (
        SourceTier.RESUME_EXPLICIT.value
        if doc_type == DocumentType.RESUME
        else SourceTier.DOCUMENT_INFERRED.value
    )

    lines = [ln.strip() for ln in cleaned.split("\n")]
    sections: list[tuple[str, list[str]]] = []
    current_heading = doc_type.value.replace("_", " ").title()
    current_lines: list[str] = []

    for line in lines:
        if not line:
            if current_lines and current_lines[-1] != "":
                current_lines.append("")
            continue
        if len(line) <= 64 and HEADING_PATTERN.match(line):
            if current_lines:
                sections.append((current_heading, current_lines))
                current_lines = []
            current_heading = line.lstrip("# ").strip()
        else:
            current_lines.append(line)

    if current_lines:
        sections.append((current_heading, current_lines))

    chunks: list[dict[str, str]] = []
    for section_hint, sec_lines in sections:
        para_text = "\n".join(sec_lines).strip()
        if not para_text:
            continue
        start = 0
        while start < len(para_text):
            end = min(start + max_chars, len(para_text))
            if end < len(para_text):
                split_at = para_text.rfind("\n", start + max_chars // 2, end)
                if split_at == -1:
                    split_at = para_text.rfind(". ", start + max_chars // 2, end)
                if split_at != -1:
                    end = split_at + 1
            snippet = para_text[start:end].strip()
            if snippet:
                chunks.append(
                    {
                        "id": uuid.uuid4().hex[:12],
                        "section_hint": section_hint[:80],
                        "content": snippet,
                        "source_tier": source_tier,
                    }
                )
            if end >= len(para_text):
                break
            start = max(end - overlap_chars, start + 1)

    return chunks
