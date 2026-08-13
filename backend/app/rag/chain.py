"""Retrieve, ground, generate, and attach citations.

The chain has exactly two exits: a grounded answer with sources, or the
no-evidence answer. There is no path that calls the model without context.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from app.rag.llm import LLM
from app.rag.prompts import NO_EVIDENCE_ANSWER, RAG_SYSTEM_PROMPT, build_user_prompt
from app.rag.retriever import Retriever
from app.rag.vector_store import StoredChunk

logger = logging.getLogger(__name__)

_CITATION_MARKER = re.compile(r"\[(\d{1,2})\]")
_MAX_SOURCE_PREVIEW = 1200


@dataclass(frozen=True)
class Source:
    """One citable passage, numbered to match the markers in the answer."""

    index: int
    document_id: int
    filename: str
    page: Optional[int]
    section: Optional[str]
    chunk_id: str
    similarity: float
    content: str


@dataclass(frozen=True)
class RAGAnswer:
    """A generated answer with the evidence it was built from."""

    answer: str
    sources: list[Source] = field(default_factory=list)
    grounded: bool = True
    candidates_considered: int = 0


def _to_source(position: int, chunk: StoredChunk) -> Source:
    """Convert a retrieved chunk into a numbered, citable Source."""
    return Source(
        index=position,
        document_id=chunk.document_id,
        filename=chunk.filename,
        page=chunk.page,
        section=chunk.section,
        chunk_id=chunk.chunk_id,
        similarity=round(chunk.similarity, 4),
        content=chunk.content[:_MAX_SOURCE_PREVIEW],
    )


class RAGChain:
    """Orchestrates retrieval and generation for one question."""

    def __init__(self, retriever: Retriever, llm: LLM) -> None:
        self._retriever = retriever
        self._llm = llm

    def answer(
        self,
        user_id: int,
        question: str,
        document_types: Optional[list[str]] = None,
        document_ids: Optional[list[int]] = None,
    ) -> RAGAnswer:
        """Answer a question strictly from the user's retrieved documents."""
        retrieval = self._retriever.retrieve(
            user_id=user_id,
            query=question,
            document_types=document_types,
            document_ids=document_ids,
        )

        if retrieval.is_empty:
            logger.info("no evidence for user=%s, skipping the LLM entirely", user_id)
            return RAGAnswer(
                answer=NO_EVIDENCE_ANSWER,
                sources=[],
                grounded=False,
                candidates_considered=retrieval.candidates_considered,
            )

        sources = [
            _to_source(position, chunk)
            for position, chunk in enumerate(retrieval.chunks, start=1)
        ]

        text = self._llm.complete(
            system=RAG_SYSTEM_PROMPT,
            user=build_user_prompt(question, retrieval.chunks),
            temperature=0.2,
            max_tokens=1024,
        )

        cited = self._cited_indexes(text, len(sources))
        used_sources = [source for source in sources if source.index in cited] or sources

        return RAGAnswer(
            answer=text,
            sources=used_sources,
            grounded=True,
            candidates_considered=retrieval.candidates_considered,
        )

    @staticmethod
    def _cited_indexes(answer: str, source_count: int) -> set[int]:
        """Extract the citation numbers the model actually used.

        Markers outside the valid range are ignored rather than trusted, so a
        hallucinated [9] against five sources cannot produce a phantom citation
        in the UI.
        """
        found: set[int] = set()
        for match in _CITATION_MARKER.finditer(answer):
            number = int(match.group(1))
            if 1 <= number <= source_count:
                found.add(number)
        return found
