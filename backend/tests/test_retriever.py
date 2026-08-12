"""Approach B: floor, quota, diversity, and an honest empty result."""
from pathlib import Path

import pytest

from app.rag.chunker import Chunk
from app.rag.embedder import FakeEmbedder
from app.rag.retriever import Retriever
from app.rag.vector_store import VectorStore


@pytest.fixture()
def store(tmp_path: Path) -> VectorStore:
    return VectorStore(
        embedder=FakeEmbedder(dimension=32),
        persist_directory=str(tmp_path / "chroma"),
        collection_name="retrieval_test",
    )


def _add(store: VectorStore, user_id: int, document_id: int, filename: str,
         document_type: str, texts: list[tuple[str, str]]) -> None:
    store.add_chunks(
        user_id=user_id, document_id=document_id, filename=filename,
        document_type=document_type,
        chunks=[
            Chunk(index=i, content=text, section=section, page=1)
            for i, (text, section) in enumerate(texts)
        ],
    )


def test_returns_nothing_when_the_store_is_empty(store: VectorStore) -> None:
    result = Retriever(store, similarity_threshold=0.0).retrieve(user_id=1, query="Java")
    assert result.chunks == []


def test_threshold_of_one_rejects_everything(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume", [("Java and Spring Boot", "Skills")])
    result = Retriever(store, similarity_threshold=1.01).retrieve(user_id=1, query="Java")
    assert result.chunks == []
    assert result.below_threshold > 0


def test_exact_match_clears_a_high_threshold(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume", [("Java and Spring Boot", "Skills")])
    result = Retriever(store, similarity_threshold=0.99).retrieve(
        user_id=1, query="Java and Spring Boot"
    )
    assert len(result.chunks) == 1


def test_quota_stops_one_document_type_taking_every_slot(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume",
         [(f"Resume passage number {i} about engineering", "Experience") for i in range(20)])
    _add(store, 1, 11, "jd.txt", "job_description",
         [(f"Requirement number {i} for the role", "Requirements") for i in range(20)])

    result = Retriever(
        store, top_k=6, per_type_quota=3, similarity_threshold=0.0
    ).retrieve(user_id=1, query="engineering role requirements")

    types = [chunk.document_type for chunk in result.chunks]
    assert len(result.chunks) == 6
    assert types.count("resume") <= 3
    assert types.count("job_description") <= 3
    assert "resume" in types and "job_description" in types


def test_quota_relaxes_when_only_one_type_exists(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume",
         [(f"Resume passage number {i}", "Experience") for i in range(20)])

    result = Retriever(
        store, top_k=6, per_type_quota=3, similarity_threshold=0.0
    ).retrieve(user_id=1, query="resume passage")

    assert len(result.chunks) == 6


def test_results_are_never_duplicated(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume",
         [(f"Passage {i}", "Experience") for i in range(20)])
    result = Retriever(store, top_k=6, similarity_threshold=0.0).retrieve(
        user_id=1, query="passage"
    )
    ids = [chunk.chunk_id for chunk in result.chunks]
    assert len(ids) == len(set(ids))


def test_results_are_ordered_by_similarity(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume",
         [(f"Passage {i}", "Experience") for i in range(20)])
    result = Retriever(store, top_k=6, similarity_threshold=0.0).retrieve(
        user_id=1, query="Passage 3"
    )
    scores = [chunk.similarity for chunk in result.chunks]
    assert scores == sorted(scores, reverse=True)


def test_another_users_chunks_are_never_retrieved(store: VectorStore) -> None:
    _add(store, 1, 10, "alice.txt", "resume", [("Alice knows Kubernetes", "Skills")])
    _add(store, 2, 20, "bob.txt", "resume", [("Bob knows COBOL", "Skills")])

    result = Retriever(store, similarity_threshold=0.0).retrieve(
        user_id=2, query="Alice knows Kubernetes"
    )
    assert all("Alice" not in chunk.content for chunk in result.chunks)


def test_document_type_scoping_is_applied(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume", [("Java Spring Boot", "Skills")])
    _add(store, 1, 11, "jd.txt", "job_description", [("Kubernetes required", "Requirements")])

    result = Retriever(store, similarity_threshold=0.0).retrieve(
        user_id=1, query="skills", document_types=["job_description"]
    )
    assert {chunk.document_type for chunk in result.chunks} == {"job_description"}


def test_top_k_is_respected(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume",
         [(f"Passage {i}", "Experience") for i in range(50)])
    result = Retriever(store, top_k=4, per_type_quota=10, similarity_threshold=0.0).retrieve(
        user_id=1, query="passage"
    )
    assert len(result.chunks) == 4


def test_blank_query_is_rejected(store: VectorStore) -> None:
    from app.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        Retriever(store).retrieve(user_id=1, query="   ")
