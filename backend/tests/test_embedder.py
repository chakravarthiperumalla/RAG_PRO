"""The embedder contract, verified against the fake so tests stay fast."""
import math

import pytest

from app.core.exceptions import EmbeddingError
from app.rag.embedder import Embedder, FakeEmbedder


@pytest.fixture()
def embedder() -> Embedder:
    return FakeEmbedder(dimension=32)


def test_embeds_a_batch_with_one_vector_per_text(embedder: Embedder) -> None:
    vectors = embedder.embed_documents(["Java Spring Boot", "MySQL indexing"])
    assert len(vectors) == 2
    assert all(len(vector) == embedder.dimension for vector in vectors)


def test_vectors_are_unit_length(embedder: Embedder) -> None:
    vector = embedder.embed_query("Kubernetes")
    assert math.isclose(math.sqrt(sum(v * v for v in vector)), 1.0, rel_tol=1e-6)


def test_embedding_is_deterministic(embedder: Embedder) -> None:
    assert embedder.embed_query("Spring Boot") == embedder.embed_query("Spring Boot")


def test_different_text_gives_different_vectors(embedder: Embedder) -> None:
    assert embedder.embed_query("Java") != embedder.embed_query("Kubernetes")


def test_empty_batch_returns_empty_list(embedder: Embedder) -> None:
    assert embedder.embed_documents([]) == []


def test_empty_query_is_rejected(embedder: Embedder) -> None:
    with pytest.raises(EmbeddingError, match="empty"):
        embedder.embed_query("   ")


@pytest.mark.slow
def test_real_model_produces_384_dimensions() -> None:
    """Downloads the model on first run. Deselect with -m 'not slow'."""
    from app.rag.embedder import HuggingFaceEmbedder

    real = HuggingFaceEmbedder()
    vector = real.embed_query("Spring Boot REST API")
    assert real.dimension == 384
    assert len(vector) == 384
