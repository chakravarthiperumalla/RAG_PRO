"""Retrieval approach C: hybrid dense + lexical.

Five mechanisms, each fixing a specific failure of plain top-k search:

  1. Fetch every candidate for the user, so no per-type or pooled cap can ever
     starve a document type before ranking even happens.
  2. Dense (cosine) and lexical (BM25) rankings, fused by reciprocal rank
     fusion, so an abstract question can still surface a chunk that is a bare
     list of exact tokens — the case pure dense search gets wrong.
  3. A similarity-or-BM25-hit eligibility test, so weak matches are dropped
     instead of padding the context, while a chunk that only the lexical
     ranker likes is not punished for a low dense score.
  4. Maximal Marginal Relevance, so five near-identical passages from the same
     Skills block cannot crowd out everything else.
  5. A per-document-type quota, so a resume-versus-JD question always retrieves
     both sides rather than filling every slot from the longer document.

An empty result is a first-class outcome, not an error to paper over.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from typing import Optional

from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.rag.lexical import bm25_scores
from app.rag.vector_store import StoredChunk, VectorStore

logger = logging.getLogger(__name__)

_RRF_K = 60


@dataclass(frozen=True)
class RetrievalResult:
    """Selected chunks plus the counters that explain the selection."""

    query: str
    chunks: list[StoredChunk]
    candidates_considered: int
    below_threshold: int

    @property
    def is_empty(self) -> bool:
        """True when nothing survived the similarity floor."""
        return not self.chunks


def _dot(left: list[float], right: list[float]) -> float:
    """Dot product. Vectors are unit length, so this is cosine similarity."""
    return sum(a * b for a, b in zip(left, right))


def _mmr_order(candidates: list[StoredChunk], lambda_: float) -> list[StoredChunk]:
    """Reorder candidates by Maximal Marginal Relevance.

    Each step picks the candidate maximising
    `lambda * similarity_to_query - (1 - lambda) * max_similarity_to_selected`,
    trading relevance against redundancy.
    """
    if len(candidates) <= 1 or not candidates[0].embedding:
        return candidates

    remaining = list(candidates)
    selected: list[StoredChunk] = [remaining.pop(0)]

    while remaining:
        best_index = 0
        best_score = float("-inf")
        for index, candidate in enumerate(remaining):
            redundancy = max(
                (_dot(candidate.embedding, chosen.embedding) for chosen in selected),
                default=0.0,
            )
            score = lambda_ * candidate.similarity - (1.0 - lambda_) * redundancy
            if score > best_score:
                best_score = score
                best_index = index
        selected.append(remaining.pop(best_index))

    return selected


class Retriever:
    """Turns a question into a small, diverse, well-sourced context set."""

    def __init__(
        self,
        vector_store: VectorStore,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None,
        mmr_lambda: Optional[float] = None,
        per_type_quota: Optional[int] = None,
    ) -> None:
        settings = get_settings()
        self._store = vector_store
        self._top_k = top_k if top_k is not None else settings.retrieval_top_k
        self._threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else settings.similarity_threshold
        )
        self._lambda = mmr_lambda if mmr_lambda is not None else settings.mmr_lambda
        self._quota = per_type_quota if per_type_quota is not None else settings.per_type_quota

    def retrieve(
        self,
        user_id: int,
        query: str,
        document_types: Optional[list[str]] = None,
        document_ids: Optional[list[int]] = None,
    ) -> RetrievalResult:
        """Retrieve context for one question, scoped to one user."""
        if not query or not query.strip():
            raise ValidationError("The question cannot be empty.")

        candidates = self._store.fetch_all(
            user_id=user_id, document_types=document_types, document_ids=document_ids
        )
        considered = len(candidates)
        if not candidates:
            return RetrievalResult(query, [], considered, 0)

        query_embedding = self._store.embed_query(query)
        candidates = [
            replace(
                chunk,
                similarity=max(0.0, min(1.0, _dot(query_embedding, chunk.embedding))),
            )
            for chunk in candidates
        ]

        # Dense ranking: similarity descending.
        dense_order = sorted(candidates, key=lambda chunk: chunk.similarity, reverse=True)

        # Lexical ranking: BM25 descending, keeping only chunks with signal.
        lexical_scores = bm25_scores([chunk.content for chunk in candidates], query)
        lexical_order = [
            chunk
            for chunk, score in sorted(
                zip(candidates, lexical_scores), key=lambda pair: pair[1], reverse=True
            )
            if score > 0.0
        ]
        lexical_hits = {chunk.chunk_id for chunk in lexical_order}

        # Reciprocal rank fusion: a chunk missing from a ranker contributes
        # nothing from it.
        fused_score: dict[str, float] = {}
        for rank, chunk in enumerate(dense_order):
            fused_score[chunk.chunk_id] = fused_score.get(chunk.chunk_id, 0.0) + 1.0 / (
                _RRF_K + rank
            )
        for rank, chunk in enumerate(lexical_order):
            fused_score[chunk.chunk_id] = fused_score.get(chunk.chunk_id, 0.0) + 1.0 / (
                _RRF_K + rank
            )

        # Eligibility preserves the honest-refusal guarantee: a chunk must
        # clear the similarity floor OR have lexical signal.
        eligible = [
            c for c in candidates if c.similarity >= self._threshold or c.chunk_id in lexical_hits
        ]
        below = considered - len(eligible)

        if not eligible:
            logger.info(
                "retrieval found nothing above threshold %.2f nor any lexical hit "
                "for user=%s (%d considered)",
                self._threshold, user_id, considered,
            )
            return RetrievalResult(query, [], considered, below)

        eligible.sort(key=lambda chunk: fused_score.get(chunk.chunk_id, 0.0), reverse=True)

        diversified = _mmr_order(eligible, self._lambda)
        chosen = self._apply_quota(diversified)
        chosen.sort(key=lambda chunk: chunk.similarity, reverse=True)

        logger.info(
            "retrieved %d chunk(s) for user=%s (%d considered, %d below threshold)",
            len(chosen), user_id, considered, below,
        )
        return RetrievalResult(query, chosen, considered, below)

    def _apply_quota(self, ordered: list[StoredChunk]) -> list[StoredChunk]:
        """Fill top_k slots, capping each document type, then relaxing the cap.

        The first pass enforces the quota so no single document type can take
        every slot. If that leaves slots unfilled — because only one type
        exists — the second pass fills the remainder without the cap.
        """
        chosen: list[StoredChunk] = []
        used: set[str] = set()
        per_type: dict[str, int] = {}

        for chunk in ordered:
            if len(chosen) >= self._top_k:
                break
            count = per_type.get(chunk.document_type, 0)
            if count >= self._quota:
                continue
            chosen.append(chunk)
            used.add(chunk.chunk_id)
            per_type[chunk.document_type] = count + 1

        if len(chosen) < self._top_k:
            for chunk in ordered:
                if len(chosen) >= self._top_k:
                    break
                if chunk.chunk_id in used:
                    continue
                chosen.append(chunk)
                used.add(chunk.chunk_id)

        return chosen
