"""ChromaDB wrapper. Every query in the system passes through this class.

User isolation is enforced in exactly one place, `_build_where`. No caller can
issue a Chroma query without a user_id filter, because no caller talks to the
collection directly.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

from app.core.config import get_settings
from app.core.exceptions import VectorStoreError
from app.rag.chunker import Chunk
from app.rag.embedder import Embedder

if TYPE_CHECKING:  # typing only; the runtime chromadb import stays lazy
    from chromadb.api.models.Collection import Collection

logger = logging.getLogger(__name__)

# Errors that mean *our* code is wrong, not that Chroma failed. Re-raised
# untouched so a bug — especially one inside _build_where, the isolation
# choke point — cannot be reported to the user as an infrastructure outage.
_PROGRAMMING_ERRORS = (NameError, AttributeError)


@dataclass(frozen=True)
class StoredChunk:
    """A retrieved chunk with everything a citation and MMR need."""

    chunk_id: str
    document_id: int
    filename: str
    document_type: str
    section: Optional[str]
    page: Optional[int]
    content: str
    similarity: float
    embedding: list[float] = field(default_factory=list)


class VectorStore:
    """Persistent Chroma collection holding one embedding per chunk."""

    def __init__(
        self,
        embedder: Embedder,
        persist_directory: Optional[str] = None,
        collection_name: Optional[str] = None,
    ) -> None:
        settings = get_settings()
        self._embedder = embedder
        self._persist_directory = persist_directory or settings.chroma_persist_directory
        self._collection_name = collection_name or settings.chroma_collection
        self._collection = None

    def _get_collection(self) -> "Collection":
        """Open the persistent collection, creating it on first use."""
        if self._collection is None:
            try:
                import chromadb
                from chromadb.config import Settings as ChromaSettings

                client = chromadb.PersistentClient(
                    path=self._persist_directory,
                    settings=ChromaSettings(anonymized_telemetry=False, allow_reset=False),
                )
                self._collection = client.get_or_create_collection(
                    name=self._collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
            except _PROGRAMMING_ERRORS:
                raise
            except Exception as exc:
                raise VectorStoreError(
                    "The vector store could not be opened.",
                    details={"path": self._persist_directory},
                ) from exc
        return self._collection

    @staticmethod
    def _build_where(user_id: int, **filters: Any) -> dict[str, Any]:
        """Build a Chroma filter that ALWAYS constrains user_id.

        This is the isolation choke point. Chroma requires an explicit $and
        once more than one condition is present, so conditions are always
        assembled here rather than by callers.
        """
        conditions: list[dict[str, Any]] = [{"user_id": {"$eq": user_id}}]

        for key, value in filters.items():
            if value is None:
                continue
            if isinstance(value, (list, tuple, set)):
                values = list(value)
                if not values:
                    continue
                conditions.append({key: {"$in": values}})
            else:
                conditions.append({key: {"$eq": value}})

        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def add_chunks(
        self,
        user_id: int,
        document_id: int,
        filename: str,
        document_type: str,
        chunks: list[Chunk],
    ) -> int:
        """Embed and store chunks, replacing any previous run for this document."""
        if not chunks:
            return 0

        self.delete_document(user_id=user_id, document_id=document_id)

        collection = self._get_collection()
        contents = [chunk.content for chunk in chunks]
        embeddings = self._embedder.embed_documents(contents)

        ids = [f"{document_id}:{chunk.index}" for chunk in chunks]
        metadatas: list[dict[str, Any]] = [
            {
                "user_id": user_id,
                "document_id": document_id,
                "document_type": document_type,
                "filename": filename,
                "chunk_id": f"{document_id}:{chunk.index}",
                "chunk_index": chunk.index,
                "section": chunk.section or "",
                "page": chunk.page if chunk.page is not None else -1,
            }
            for chunk in chunks
        ]

        try:
            collection.add(
                ids=ids, embeddings=embeddings, documents=contents, metadatas=metadatas
            )
            # Chroma silently DROPS a row whose id already exists rather than
            # raising, so a bare `return len(ids)` would report success for
            # data that was never stored. Read the ids back and confirm they
            # belong to this user before claiming the write succeeded.
            stored = collection.get(ids=ids, include=["metadatas"])
        except _PROGRAMMING_ERRORS:
            raise
        except Exception as exc:
            raise VectorStoreError(
                "Failed to store document vectors.", details={"document_id": document_id}
            ) from exc

        stored_metadatas = stored.get("metadatas") or []
        persisted = sum(
            1 for metadata in stored_metadatas if metadata.get("user_id") == user_id
        )
        if persisted != len(ids):
            raise VectorStoreError(
                "The vector store did not persist every chunk of this document.",
                details={"document_id": document_id, "expected": len(ids), "stored": persisted},
            )

        logger.info("stored %d vector(s) for document %s", len(ids), document_id)
        return len(ids)

    def search(
        self,
        user_id: int,
        query: str,
        n_results: int,
        document_types: Optional[list[str]] = None,
        document_ids: Optional[list[int]] = None,
    ) -> list[StoredChunk]:
        """Return the nearest chunks belonging to this user, most similar first."""
        collection = self._get_collection()
        try:
            total = collection.count()
        except _PROGRAMMING_ERRORS:
            raise
        except Exception as exc:
            raise VectorStoreError("The vector store is unavailable.") from exc

        if total == 0:
            return []

        query_embedding = self._embedder.embed_query(query)
        where = self._build_where(
            user_id, document_type=document_types, document_id=document_ids
        )

        try:
            raw = collection.query(
                query_embeddings=[query_embedding],
                n_results=min(n_results, total),
                where=where,
                include=["documents", "metadatas", "distances", "embeddings"],
            )
        except _PROGRAMMING_ERRORS:
            raise
        except Exception as exc:
            raise VectorStoreError("The vector search failed.") from exc

        return self._to_stored_chunks(raw)

    def embed_query(self, text: str) -> list[float]:
        """Embed a query with the same model used for stored chunks."""
        return self._embedder.embed_query(text)

    def fetch_all(
        self,
        user_id: int,
        document_types: Optional[list[str]] = None,
        document_ids: Optional[list[int]] = None,
    ) -> list[StoredChunk]:
        """Return every stored chunk for this user, with its embedding.

        Hybrid retrieval ranks in memory, so it needs the whole candidate set
        rather than a pre-ranked top-k. At this product's scale a user has
        tens to low hundreds of chunks, so this is a small read.

        `similarity` is 0.0 here — there is no query to compare against. The
        retriever computes it from the returned embedding.
        """
        collection = self._get_collection()
        where = self._build_where(
            user_id, document_type=document_types, document_id=document_ids
        )
        try:
            raw = collection.get(
                where=where, include=["documents", "metadatas", "embeddings"]
            )
        except _PROGRAMMING_ERRORS:
            raise
        except Exception as exc:
            raise VectorStoreError("Failed to read stored chunks.") from exc

        return self._to_stored_chunks(
            {
                "documents": [raw.get("documents") or []],
                "metadatas": [raw.get("metadatas") or []],
                "distances": [[1.0] * len(raw.get("documents") or [])],
                "embeddings": [raw.get("embeddings")]
                if raw.get("embeddings") is not None
                else None,
            }
        )

    @staticmethod
    def _to_stored_chunks(raw: dict[str, Any]) -> list[StoredChunk]:
        """Flatten Chroma's batched response into StoredChunk objects.

        Chroma returns cosine *distance*; similarity is 1 - distance, clamped
        because floating point occasionally yields a hair below zero.
        """
        documents = (raw.get("documents") or [[]])[0]
        metadatas = (raw.get("metadatas") or [[]])[0]
        distances = (raw.get("distances") or [[]])[0]

        # chromadb 1.x returns embeddings as numpy arrays. A plain truthiness
        # test on one raises "truth value of an array is ambiguous", so length
        # and None are checked explicitly.
        embeddings_raw = raw.get("embeddings")
        if embeddings_raw is not None and len(embeddings_raw) > 0:
            embeddings = embeddings_raw[0]
        else:
            embeddings = [[] for _ in documents]

        results: list[StoredChunk] = []
        for content, metadata, distance, embedding in zip(
            documents, metadatas, distances, embeddings
        ):
            page = metadata.get("page", -1)
            section = metadata.get("section") or None
            results.append(
                StoredChunk(
                    chunk_id=str(metadata.get("chunk_id", "")),
                    document_id=int(metadata.get("document_id", 0)),
                    filename=str(metadata.get("filename", "")),
                    document_type=str(metadata.get("document_type", "other")),
                    section=section,
                    page=None if page in (-1, None) else int(page),
                    content=content,
                    similarity=max(0.0, min(1.0, 1.0 - float(distance))),
                    embedding=list(embedding) if embedding is not None else [],
                )
            )
        return results

    def delete_document(self, user_id: int, document_id: int) -> None:
        """Delete one document's vectors, scoped to its owner."""
        collection = self._get_collection()
        where = self._build_where(user_id, document_id=document_id)
        try:
            collection.delete(where=where)
        except _PROGRAMMING_ERRORS:
            raise
        except Exception as exc:
            raise VectorStoreError(
                "Failed to delete document vectors.", details={"document_id": document_id}
            ) from exc

    def delete_user(self, user_id: int) -> None:
        """Delete every vector belonging to a user."""
        collection = self._get_collection()
        where = self._build_where(user_id)
        try:
            collection.delete(where=where)
        except _PROGRAMMING_ERRORS:
            raise
        except Exception as exc:
            raise VectorStoreError("Failed to delete user vectors.") from exc

    def count(self, user_id: int) -> int:
        """Number of stored chunks for one user."""
        collection = self._get_collection()
        where = self._build_where(user_id)
        try:
            result = collection.get(where=where, include=[])
        except _PROGRAMMING_ERRORS:
            raise
        except Exception as exc:
            raise VectorStoreError("Failed to count user vectors.") from exc
        return len(result.get("ids", []))
