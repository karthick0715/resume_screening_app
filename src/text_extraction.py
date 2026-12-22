"""Text extraction for PDF / DOCX / TXT.

The extraction logic is Task 1 of Resume_Scanner.ipynb (PyMuPDF for PDF,
python-docx paragraphs + table cells for DOCX, utf-8 with errors ignored for
TXT). The only additions are safety limits, because uploads are untrusted:
a page cap for PDFs, a character cap for the result, and a typed error so a
corrupted file fails on its own instead of stopping the whole screening.
"""
from __future__ import annotations

import io
import os
import zipfile

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24.3
except ImportError:  # older PyMuPDF only ships the 'fitz' name
    import fitz
from docx import Document


class ExtractionError(Exception):
    """Raised when a file cannot be read as the format its extension claims."""


def extract_text_from_pdf(pdf_path, max_pages: int = 40) -> str:
    try:
        doc = fitz.open(pdf_path)
    except Exception as exc:  # PyMuPDF raises several types for bad files
        raise ExtractionError("The PDF file is corrupted or unreadable.") from exc
    try:
        if doc.needs_pass:
            raise ExtractionError("The PDF is password protected.")
        pages = []
        for i, page in enumerate(doc):
            if i >= max_pages:
                break
            pages.append(page.get_text())
        return "\n".join(pages)
    finally:
        doc.close()


def extract_text_from_docx(docx_path) -> str:
    if not zipfile.is_zipfile(docx_path):
        raise ExtractionError("The DOCX file is corrupted or not a real Word document.")
    try:
        document = Document(docx_path)
    except Exception as exc:
        raise ExtractionError("The DOCX file is corrupted or unreadable.") from exc
    parts = []
    for para in document.paragraphs:
        parts.append(para.text)
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def extract_text_from_txt(txt_path) -> str:
    with open(txt_path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def extract_text(file_path, max_pages: int = 40, max_chars: int = 100_000) -> str:
    """Dispatch on extension, exactly like the notebook's ``extract_text``."""
    ext = os.path.splitext(str(file_path))[1].lower()
    if ext == ".pdf":
        text = extract_text_from_pdf(file_path, max_pages=max_pages)
    elif ext == ".docx":
        text = extract_text_from_docx(file_path)
    elif ext == ".txt":
        text = extract_text_from_txt(file_path)
    else:
        raise ExtractionError(f"Unsupported file type: {ext or 'none'}")
    text = (text or "").replace("\x00", "")
    return text[:max_chars]


def extract_text_from_bytes(data: bytes, filename: str, tmp_dir, **limits) -> str:
    """Extract from an in-memory upload by writing a temp file, then deleting it."""
    import tempfile

    ext = os.path.splitext(filename)[1].lower()
    if ext == ".txt":
        return io.BytesIO(data).read().decode("utf-8", errors="ignore").replace("\x00", "")[
            : limits.get("max_chars", 100_000)
        ]
    fd, path = tempfile.mkstemp(suffix=ext, dir=tmp_dir)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        return extract_text(path, **limits)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
