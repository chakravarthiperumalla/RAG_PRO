"""Embedding generation behind a narrow interface.

The interface exists so tests inject a deterministic fake instead of loading a
90MB transformer, and so the model can be swapped through configuration.
"""
from __future__ import annotations

import hashlib
import logging
import math
import struct
from functools import lru_cache
from typing import TYPE_CHECKING, Optional, Protocol, runtime_checkable

from app.core.config import get_settings
from app.core.exceptions import EmbeddingError

if TYPE_CHECKING:  # import only for typing; the runtime import stays lazy
    from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

# Errors that mean *our* code is wrong, not that the model or network failed.
# They are re-raised untouched so a typo cannot masquerade as an outage.
_PROGRAMMING_ERRORS = (NameError, AttributeError)


@runtime_checkable
class Embedder(Protocol):
    """Anything that turns text into unit-length vectors."""

    @property
    def dimension(self) -> int:
        """Length of every vector this embedder produces."""
        ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of passages."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a single search query."""
        ...


def _normalise(vector: list[float]) -> list[float]:
    """Scale a vector to unit length so cosine distance behaves predictably."""
    magnitude = math.sqrt(sum(value * value for value in vector))
    if magnitude == 0.0:
        return vector
    return [value / magnitude for value in vector]


class HuggingFaceEmbedder:
    """sentence-transformers on CPU. The model loads lazily on first use."""

    def __init__(self, model_name: Optional[str] = None) -> None:
        self._model_name = model_name or get_settings().embedding_model
        self._model = None
        self._dimension: Optional[int] = None

    def _load(self) -> "SentenceTransformer":
        """Load the transformer once, converting any failure into EmbeddingError."""
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer

                logger.info("loading embedding model %s", self._model_name)
                self._model = SentenceTransformer(self._model_name, device="cpu")
                self._dimension = int(self._model.get_sentence_embedding_dimension())
                logger.info("embedding model ready, dimension=%d", self._dimension)
            except _PROGRAMMING_ERRORS:
                raise
            except Exception as exc:
                raise EmbeddingError(
                    "The embedding model could not be loaded. "
                    "Check EMBEDDING_MODEL and network access for the first download.",
                    details={"model": self._model_name},
                ) from exc
        return self._model

    @property
    def dimension(self) -> int:
        """Vector length, determined by loading the model if necessary."""
        self._load()
        assert self._dimension is not None
        return self._dimension

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of passages, normalised to unit length."""
        if not texts:
            return []
        model = self._load()
        try:
            vectors = model.encode(
                texts,
                batch_size=32,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        except _PROGRAMMING_ERRORS:
            raise
        except Exception as exc:
            raise EmbeddingError(
                "Failed to embed the document.", details={"count": len(texts)}
            ) from exc
        return [vector.tolist() for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query."""
        if not text or not text.strip():
            raise EmbeddingError("Cannot embed empty text.")
        return self.embed_documents([text])[0]


class FakeEmbedder:
    """Deterministic hash-based embedder for tests. No model, no network.

    Vectors are meaningless semantically but stable and unit length, which is
    all the storage and retrieval mechanics need in order to be tested.
    """

    def __init__(self, dimension: int = 32) -> None:
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        """Configured vector length."""
        return self._dimension

    def _vector_for(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.strip().lower().encode("utf-8")).digest()
        raw: list[float] = []
        counter = 0
        while len(raw) < self._dimension:
            block = hashlib.sha256(digest + struct.pack("<I", counter)).digest()
            for offset in range(0, len(block), 4):
                if len(raw) >= self._dimension:
                    break
                (value,) = struct.unpack("<I", block[offset : offset + 4])
                raw.append((value / 2**31) - 1.0)
            counter += 1
        return _normalise(raw)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch deterministically."""
        return [self._vector_for(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        """Embed one query deterministically."""
        if not text or not text.strip():
            raise EmbeddingError("Cannot embed empty text.")
        return self._vector_for(text)


@lru_cache
def get_embedder() -> Embedder:
    """Return the process-wide embedder. Cached so the model loads once."""
    return HuggingFaceEmbedder()
