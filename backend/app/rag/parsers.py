"""Turn PDF, DOCX, TXT, and Markdown files into clean, page-tagged text.

This module knows nothing about HTTP, the database, or FastAPI.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.core.exceptions import DocumentParseError

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = frozenset({"pdf", "docx", "txt", "md", "markdown"})

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PAGE_FURNITURE = re.compile(r"(?im)^\s*page\s+\d+\s*(of\s+\d+)?\s*$")
_HYPHEN_WRAP = re.compile(r"(\w)-\n(\w)")
_MANY_NEWLINES = re.compile(r"\n{3,}")
_HORIZONTAL_SPACE = re.compile(r"[ \t\r\f\v]+")

_MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_MD_FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
_MD_EMPHASIS = re.compile(r"(\*\*|__|\*|_|`)")
_MD_HEADING = re.compile(r"(?m)^#{1,6}\s*")
_MD_BULLET = re.compile(r"(?m)^\s*[-*+]\s+")


@dataclass(frozen=True)
class ParsedPage:
    """One unit of extracted text. `page` is None for formats without pages."""

    page: Optional[int]
    text: str


def clean_text(raw: str) -> str:
    """Normalise extracted text without destroying its section structure.

    Paragraph breaks survive because the chunker uses them to detect sections.
    """
    text = unicodedata.normalize("NFKC", raw)
    # Replace with a space, not "": deleting a control char outright can fuse
    # the words on either side of it into one token.
    text = _CONTROL_CHARS.sub(" ", text)
    text = _HYPHEN_WRAP.sub(r"\1\2", text)
    text = _PAGE_FURNITURE.sub("", text)
    text = _HORIZONTAL_SPACE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _MANY_NEWLINES.sub("\n\n", text)
    return text.strip()


def _strip_markdown(raw: str) -> str:
    """Reduce Markdown to prose, keeping link text and code bodies."""
    text = _MD_FENCE.sub(r"\1", raw)
    text = _MD_IMAGE.sub("", text)
    text = _MD_LINK.sub(r"\1", text)
    text = _MD_HEADING.sub("", text)
    text = _MD_BULLET.sub("", text)
    return _MD_EMPHASIS.sub("", text)


def _read_text_file(path: Path) -> str:
    """Read a text file, tolerating a non-UTF-8 encoding."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        logger.warning("falling back to latin-1 for %s", path.name)
        return path.read_text(encoding="latin-1")


def _parse_pdf(path: Path) -> list[ParsedPage]:
    """Extract text from a PDF, one ParsedPage per page that yields content."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    # Deliberately NOT a bare `except Exception`: that would swallow a
    # NameError or AttributeError from our own code and report a genuine bug
    # to the user as "this PDF is corrupt", making it undiagnosable.
    pdf_failures = (PdfReadError, OSError, ValueError, KeyError, TypeError, IndexError)

    try:
        reader = PdfReader(str(path))
    except pdf_failures as exc:
        raise DocumentParseError(
            "The PDF could not be read. It may be corrupt.",
            details={"filename": path.name},
        ) from exc

    if reader.is_encrypted:
        # decrypt() does NOT raise on a wrong password — it returns
        # PasswordType.NOT_DECRYPTED, which is 0 and therefore falsy. Relying
        # on an exception here left this message dead for the common case, and
        # an encrypted PDF was reported to the user as "corrupt" instead.
        if not reader.decrypt(""):
            raise DocumentParseError(
                "This PDF is password protected. Remove the password and upload it again.",
                details={"filename": path.name},
            )

    try:
        pages = [
            ParsedPage(page=index, text=clean_text(page.extract_text() or ""))
            for index, page in enumerate(reader.pages, start=1)
        ]
    except pdf_failures as exc:
        raise DocumentParseError(
            "The PDF could not be read. It may be corrupt.",
            details={"filename": path.name},
        ) from exc

    return [page for page in pages if page.text]


def _parse_docx(path: Path) -> list[ParsedPage]:
    """Extract text from a DOCX, flattening paragraphs and table rows."""
    from docx import Document as DocxDocument

    try:
        document = DocxDocument(str(path))
    except Exception as exc:
        raise DocumentParseError(
            "The Word document could not be read. It may be corrupt.",
            details={"filename": path.name},
        ) from exc

    blocks = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                blocks.append(" | ".join(cells))

    return [ParsedPage(page=None, text=clean_text("\n".join(blocks)))]


def parse_document(path: Path, file_type: str) -> list[ParsedPage]:
    """Extract cleaned text from a document, one entry per page where available.

    Raises DocumentParseError for a missing file, an unsupported extension,
    a corrupt file, or a document containing no readable text.
    """
    extension = file_type.lower().lstrip(".")
    if extension not in SUPPORTED_EXTENSIONS:
        raise DocumentParseError(
            f"Unsupported file type '{extension}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}.",
            details={"filename": path.name},
        )

    if not path.is_file():
        raise DocumentParseError("File not found.", details={"path": str(path)})

    if extension == "pdf":
        pages = _parse_pdf(path)
    elif extension == "docx":
        pages = _parse_docx(path)
    elif extension in {"md", "markdown"}:
        pages = [ParsedPage(page=None, text=clean_text(_strip_markdown(_read_text_file(path))))]
    else:
        pages = [ParsedPage(page=None, text=clean_text(_read_text_file(path)))]

    pages = [page for page in pages if page.text.strip()]
    if not pages:
        raise DocumentParseError(
            "The document contains no readable text. "
            "If it is a scanned PDF, it needs OCR before upload.",
            details={"filename": path.name},
        )

    logger.info("parsed %s (%s) into %d page(s)", path.name, extension, len(pages))
    return pages
