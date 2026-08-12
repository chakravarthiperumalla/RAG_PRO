"""Storage, retrieval, and the guarantee that users cannot see each other."""
from pathlib import Path

import pytest

from app.core.exceptions import VectorStoreError
from app.rag.chunker import Chunk
from app.rag.embedder import FakeEmbedder
from app.rag.vector_store import VectorStore


@pytest.fixture()
def store(tmp_path: Path) -> VectorStore:
    return VectorStore(
        embedder=FakeEmbedder(dimension=32),
        persist_directory=str(tmp_path / "chroma"),
        collection_name="test_chunks",
    )


def _chunks(*pairs: tuple[str, str]) -> list[Chunk]:
    return [
        Chunk(index=i, content=content, section=section, page=1)
        for i, (content, section) in enumerate(pairs)
    ]


def test_add_returns_the_number_stored(store: VectorStore) -> None:
    added = store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("Java and Spring Boot", "Skills"), ("B.Tech CSE", "Education")),
    )
    assert added == 2
    assert store.count(user_id=1) == 2


def test_search_returns_metadata_for_citations(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("Java and Spring Boot", "Skills")),
    )
    results = store.search(user_id=1, query="Java and Spring Boot", n_results=5)
    assert len(results) == 1
    hit = results[0]
    assert hit.chunk_id == "10:0"
    assert hit.filename == "resume.pdf"
    assert hit.section == "Skills"
    assert hit.document_type == "resume"
    assert hit.page == 1
    assert 0.0 <= hit.similarity <= 1.0


def test_user_two_cannot_see_user_ones_chunks(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="alice.pdf", document_type="resume",
        chunks=_chunks(("Alice knows Kubernetes", "Skills")),
    )
    store.add_chunks(
        user_id=2, document_id=20, filename="bob.pdf", document_type="resume",
        chunks=_chunks(("Bob knows COBOL", "Skills")),
    )

    results = store.search(user_id=2, query="Alice knows Kubernetes", n_results=10)
    assert all(hit.document_id == 20 for hit in results)
    assert not any("Alice" in hit.content for hit in results)


def test_empty_store_returns_no_results(store: VectorStore) -> None:
    assert store.search(user_id=1, query="anything", n_results=5) == []


def test_filter_by_document_type(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("Java and Spring Boot", "Skills")),
    )
    store.add_chunks(
        user_id=1, document_id=11, filename="jd.pdf", document_type="job_description",
        chunks=_chunks(("Requires Kubernetes", "Requirements")),
    )

    results = store.search(
        user_id=1, query="Java", n_results=10, document_types=["job_description"]
    )
    assert {hit.document_type for hit in results} == {"job_description"}


def test_delete_document_removes_only_that_document(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("Java", "Skills")),
    )
    store.add_chunks(
        user_id=1, document_id=11, filename="jd.pdf", document_type="job_description",
        chunks=_chunks(("Kubernetes", "Requirements")),
    )

    store.delete_document(user_id=1, document_id=10)
    assert store.count(user_id=1) == 1
    assert all(hit.document_id == 11 for hit in store.search(user_id=1, query="x", n_results=10))


def test_delete_document_cannot_delete_another_users(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="alice.pdf", document_type="resume",
        chunks=_chunks(("Alice", "Skills")),
    )
    store.delete_document(user_id=2, document_id=10)
    assert store.count(user_id=1) == 1


def test_reingesting_a_document_replaces_its_chunks(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("old text", "Skills"), ("more old", "Experience")),
    )
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("new text", "Skills")),
    )
    assert store.count(user_id=1) == 1


def test_adding_no_chunks_is_a_no_op(store: VectorStore) -> None:
    assert store.add_chunks(
        user_id=1, document_id=10, filename="r.pdf", document_type="resume", chunks=[]
    ) == 0


def test_embeddings_are_returned_for_mmr(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("Java", "Skills")),
    )
    hit = store.search(user_id=1, query="Java", n_results=5)[0]
    assert len(hit.embedding) == 32


def test_a_cross_user_id_collision_raises_instead_of_reporting_success(
    store: VectorStore,
) -> None:
    """Chroma drops id-colliding rows silently; we must not call that success."""
    store.add_chunks(
        user_id=1, document_id=10, filename="alice.pdf", document_type="resume",
        chunks=_chunks(("Alice content", "Skills")),
    )

    with pytest.raises(VectorStoreError, match="did not persist"):
        store.add_chunks(
            user_id=2, document_id=10, filename="bob.pdf", document_type="resume",
            chunks=_chunks(("Bob content", "Skills")),
        )

    # Alice's data must be untouched by the failed write.
    assert store.count(user_id=1) == 1
    assert store.search(user_id=1, query="Alice content", n_results=5)[0].content == "Alice content"


def test_programming_errors_are_not_relabelled_as_vector_store_failures(
    store: VectorStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bug in our own code must surface, not look like a Chroma outage."""
    def _boom(*args: object, **kwargs: object) -> None:
        raise AttributeError("simulated bug in our own code")

    monkeypatch.setattr(store, "_build_where", _boom)

    with pytest.raises(AttributeError, match="simulated bug"):
        store.count(user_id=1)
