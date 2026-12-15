"""Plain-text extraction from PDF and DOCX bytes. Pure/synchronous: call via to_thread."""

import io

from docx import Document
from pypdf import PdfReader

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class ExtractionError(Exception):
    """The file could not be parsed (corrupt, encrypted, ...)."""


def _clean(text: str) -> str:
    # Postgres text columns reject NUL bytes.
    text = text.replace("\x00", "")
    lines = [ln.rstrip() for ln in text.splitlines()]
    return "\n".join(lines).strip()


def _pdf_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise ExtractionError("PDF is password protected")
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _docx_text(data: bytes) -> str:
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


def extract_text(data: bytes, mime_type: str) -> str:
    try:
        raw = _pdf_text(data) if mime_type == PDF_MIME else _docx_text(data)
    except ExtractionError:
        raise
    except Exception as exc:  # parser libs raise many different types
        raise ExtractionError(f"Could not read document: {exc}") from exc
    return _clean(raw)
