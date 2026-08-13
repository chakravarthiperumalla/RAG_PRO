"""Section-aware chunking.

Blind fixed-size splitting produces citations that read "chunk 7", which are
useless to a reader. This module detects the semantic section a passage came
from first, splits only within that section, and carries the label through to
retrieval so a citation can read "Resume.pdf — Skills".
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import get_settings
from app.models import DocumentType
from app.rag.parsers import ParsedPage

logger = logging.getLogger(__name__)

# Canonical section -> patterns that introduce it. Order matters: the first
# match wins, so more specific labels must precede more general ones.
_SECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Skills", re.compile(r"^(technical\s+|core\s+|key\s+)?skills?(\s*[&/and]+\s*\w+)?$")),
    ("Experience", re.compile(r"^(work\s+|professional\s+|employment\s+)?experience$")),
    ("Experience", re.compile(r"^(employment|work)\s+history$")),
    ("Education", re.compile(r"^education(al)?(\s+background)?$")),
    ("Projects", re.compile(r"^(key\s+|personal\s+|academic\s+)?projects?$")),
    ("Certifications", re.compile(r"^certifications?(\s+(and|&)\s+licen[cs]es)?$")),
    ("Certifications", re.compile(r"^licen[cs]es?(\s+(and|&)\s+certifications?)?$")),
    ("Summary", re.compile(r"^(professional\s+)?(summary|profile|objective|about( me)?)$")),
    ("Achievements", re.compile(r"^(achievements?|accomplishments?|awards?)$")),
    ("Publications", re.compile(r"^publications?$")),
    ("Responsibilities", re.compile(r"^(key\s+)?responsibilities$")),
    ("Responsibilities", re.compile(r"^(what you.?ll do|the role|role overview|about the role)$")),
    ("Requirements", re.compile(r"^(required\s+)?(skills?|requirements?|must[- ]haves?)$")),
    ("Requirements", re.compile(r"^(minimum|basic)\s+(qualifications?|requirements?)$")),
    ("Requirements", re.compile(r"^what (we.?re looking for|you.?ll need)$")),
    ("Qualifications", re.compile(r"^(preferred|desired|nice[- ]to[- ]have)\s*(qualifications?|skills?)?$")),
    ("Qualifications", re.compile(r"^qualifications?$")),
    ("Benefits", re.compile(r"^(benefits|perks|compensation|what we offer)$")),
    ("Company", re.compile(r"^(about (us|the company)|company( overview| info(rmation)?)?|culture)$")),
]

_MAX_HEADING_WORDS = 6
_MAX_HEADING_CHARS = 60
_TRAILING_PUNCTUATION = re.compile(r"[:\-–—\s]+$")


@dataclass(frozen=True)
class Chunk:
    """One retrievable passage with the provenance a citation needs."""

    index: int
    content: str
    section: Optional[str]
    page: Optional[int]


def _match_section(line: str) -> Optional[str]:
    """Return the canonical section name if this line is a heading."""
    stripped = line.strip()
    if not stripped or len(stripped) > _MAX_HEADING_CHARS:
        return None
    if len(stripped.split()) > _MAX_HEADING_WORDS:
        return None

    normalised = _TRAILING_PUNCTUATION.sub("", stripped).strip().lower()
    if not normalised:
        return None

    for name, pattern in _SECTION_PATTERNS:
        if pattern.match(normalised):
            return name
    return None


def _split_into_sections(text: str) -> list[tuple[Optional[str], str]]:
    """Partition text into (section_name, body) pairs in document order.

    The canonical section name is kept as the body's first line, not just as
    metadata. A chunk that does not contain its own heading is invisible to
    lexical search for that heading's terms — a Requirements block listing
    "Docker and Kubernetes" scored 0.0 against a question about requirements
    purely because the word never appeared in its text.
    """
    sections: list[tuple[Optional[str], list[str]]] = []
    current_name: Optional[str] = None
    current_body: list[str] = []

    for line in text.split("\n"):
        matched = _match_section(line)
        if matched is not None:
            if current_body:
                sections.append((current_name, current_body))
            current_name = matched
            current_body = [matched]
        else:
            current_body.append(line)

    if current_body:
        sections.append((current_name, current_body))

    return [
        (name, "\n".join(body).strip())
        for name, body in sections
        if "\n".join(body).strip()
    ]


def chunk_pages(
    pages: list[ParsedPage],
    document_type: DocumentType,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
) -> list[Chunk]:
    """Split parsed pages into section-labelled chunks with contiguous indexes.

    Sections are detected first and never merged across a boundary, so a
    Skills block and an Education block cannot land in the same chunk. Only
    oversized sections are split, using a recursive character splitter that
    prefers paragraph then sentence boundaries.
    """
    settings = get_settings()
    size = chunk_size if chunk_size is not None else settings.chunk_size
    overlap = chunk_overlap if chunk_overlap is not None else settings.chunk_overlap

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size,
        chunk_overlap=overlap,
        separators=["\n\n", "\n", ". ", "; ", ", ", " ", ""],
        length_function=len,
        keep_separator=False,
    )

    chunks: list[Chunk] = []
    index = 0

    for parsed_page in pages:
        if not parsed_page.text.strip():
            continue

        for section_name, body in _split_into_sections(parsed_page.text):
            for piece in splitter.split_text(body):
                content = piece.strip()
                if not content:
                    continue
                chunks.append(
                    Chunk(
                        index=index,
                        content=content,
                        section=section_name,
                        page=parsed_page.page,
                    )
                )
                index += 1

    logger.info(
        "chunked %d page(s) of %s into %d chunk(s)",
        len(pages), document_type.value, len(chunks),
    )
    return chunks
