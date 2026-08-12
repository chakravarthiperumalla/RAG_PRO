"""The chain's grounding guarantees."""
from pathlib import Path

import pytest

from app.core.exceptions import LLMError
from app.rag.chain import RAGChain
from app.rag.chunker import Chunk
from app.rag.embedder import FakeEmbedder
from app.rag.llm import FakeLLM
from app.rag.prompts import NO_EVIDENCE_ANSWER, RAG_SYSTEM_PROMPT, build_context_block
from app.rag.retriever import Retriever
from app.rag.vector_store import VectorStore


@pytest.fixture()
def store(tmp_path: Path) -> VectorStore:
    store = VectorStore(
        embedder=FakeEmbedder(dimension=32),
        persist_directory=str(tmp_path / "chroma"),
        collection_name="chain_test",
    )
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=[
            Chunk(index=0, content="Java, Spring Boot, MySQL, REST APIs", section="Skills", page=2),
            Chunk(index=1, content="Travel and Tourism booking platform", section="Projects", page=3),
        ],
    )
    return store


def _chain(store: VectorStore, llm: FakeLLM, threshold: float = 0.0) -> RAGChain:
    return RAGChain(Retriever(store, similarity_threshold=threshold), llm)


def test_answer_carries_citation_metadata(store: VectorStore) -> None:
    llm = FakeLLM(response="You know Java and Spring Boot [1].")
    result = _chain(store, llm).answer(user_id=1, question="What are my skills?")

    assert result.grounded is True
    assert len(result.sources) == 1
    source = result.sources[0]
    assert source.index == 1
    assert source.filename == "resume.pdf"
    assert source.section in {"Skills", "Projects"}
    assert source.chunk_id.startswith("10:")


def test_context_is_actually_sent_to_the_model(store: VectorStore) -> None:
    llm = FakeLLM()
    _chain(store, llm).answer(user_id=1, question="What are my skills?")

    assert llm.call_count == 1
    assert llm.last_system == RAG_SYSTEM_PROMPT
    assert "Spring Boot" in (llm.last_user or "")
    assert "[1]" in (llm.last_user or "")


def test_no_evidence_returns_the_honest_answer_without_calling_the_model(
    store: VectorStore,
) -> None:
    llm = FakeLLM()
    chain = _chain(store, llm, threshold=1.01)
    result = chain.answer(user_id=1, question="Do I know Haskell?")

    assert result.answer == NO_EVIDENCE_ANSWER
    assert result.grounded is False
    assert result.sources == []
    assert llm.call_count == 0


def test_a_user_with_no_documents_gets_the_no_evidence_answer(store: VectorStore) -> None:
    llm = FakeLLM()
    result = _chain(store, llm).answer(user_id=99, question="What are my skills?")

    assert result.grounded is False
    assert llm.call_count == 0


def test_llm_failure_propagates_and_never_fabricates(store: VectorStore) -> None:
    chain = _chain(store, FakeLLM(raise_error=True))
    with pytest.raises(LLMError):
        chain.answer(user_id=1, question="What are my skills?")


def test_only_cited_sources_are_returned(store: VectorStore) -> None:
    llm = FakeLLM(response="Only the first block matters [1].")
    result = _chain(store, llm).answer(user_id=1, question="skills and projects")

    assert [source.index for source in result.sources] == [1]


def test_out_of_range_citations_are_ignored(store: VectorStore) -> None:
    llm = FakeLLM(response="This cites a block that does not exist [9].")
    result = _chain(store, llm).answer(user_id=1, question="skills")

    assert all(source.index <= len(result.sources) for source in result.sources)
    assert 9 not in {source.index for source in result.sources}


def test_uncited_answer_still_exposes_its_evidence(store: VectorStore) -> None:
    llm = FakeLLM(response="An answer with no citation markers at all.")
    result = _chain(store, llm).answer(user_id=1, question="skills")

    assert len(result.sources) >= 1


def test_context_block_is_numbered_and_labelled(store: VectorStore) -> None:
    chunks = store.search(user_id=1, query="Java", n_results=2)
    block = build_context_block(chunks)

    assert "[1]" in block
    assert "resume.pdf" in block
