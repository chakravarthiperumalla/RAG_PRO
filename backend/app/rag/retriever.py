"""Retrieval approach B.

Four mechanisms, each fixing a specific failure of plain top-k search:

  1. Over-fetch, so later filtering has candidates to work with.
  2. A similarity floor, so weak matches are dropped instead of padding the
     context and inviting the model to invent connections.
  3. Maximal Marginal Relevance, so five near-identical passages from the same
     Skills block cannot crowd out everything else.
  4. A per-document-type quota, so a resume-versus-JD question always retrieves
     both sides rather than filling every slot from the longer document.

An empty result is a first-class outcome, not an error to paper over.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.rag.vector_store import StoredChunk, VectorStore

logger = logging.getLogger(__name__)

_OVERSAMPLE_FACTOR = 5
_MAX_CANDIDATES = 100

# Every document type the assistant reasons over. Retrieval fetches candidates
# per type rather than from one pooled query, because a single pooled fetch is
# capped and a long resume can push every job-description chunk below the cap —
# the quota then never sees them, and "always retrieves both sides" silently
# becomes false. Demonstrated: 300 resume chunks vs 2 JD chunks returned zero
# JD chunks under a pooled fetch.
_ALL_DOCUMENT_TYPES = (
    "resume",
    "job_description",
    "company_info",
    "interview_prep",
    "other",
)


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

        fetch = min(self._top_k * _OVERSAMPLE_FACTOR, _MAX_CANDIDATES)

        # One fetch per document type, so a type that exists but ranks below a
        # pooled cap still reaches the quota pass. Types with no stored chunks
        # simply return nothing, so the extra queries cost almost nothing.
        types_to_search = list(document_types) if document_types else list(_ALL_DOCUMENT_TYPES)

        candidates: list[StoredChunk] = []
        for document_type in types_to_search:
            candidates.extend(
                self._store.search(
                    user_id=user_id,
                    query=query,
                    n_results=fetch,
                    document_types=[document_type],
                    document_ids=document_ids,
                )
            )
        candidates.sort(key=lambda chunk: chunk.similarity, reverse=True)
        considered = len(candidates)

        surviving = [c for c in candidates if c.similarity >= self._threshold]
        below = considered - len(surviving)

        if not surviving:
            logger.info(
                "retrieval found nothing above threshold %.2f for user=%s (%d considered)",
                self._threshold, user_id, considered,
            )
            return RetrievalResult(query, [], considered, below)

        diversified = _mmr_order(surviving, self._lambda)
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
