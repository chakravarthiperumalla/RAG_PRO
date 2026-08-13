"""BM25 lexical ranking: the keyword half of hybrid retrieval."""
from app.rag.lexical import bm25_scores, tokenize


def test_tokenize_lowercases_and_drops_stopwords() -> None:
    assert tokenize("The Quick Brown Fox") == ["quick", "brown", "fox"]
    assert tokenize("This is a test of the requirements") == ["test", "requirements"]


def test_tokenize_keeps_special_characters_inside_tokens() -> None:
    tokens = tokenize("Experience with C++, C#, and Node.js required")
    assert "c++" in tokens
    assert "c#" in tokens
    assert "node.js" in tokens


def test_bm25_scores_empty_corpus_returns_empty_list() -> None:
    assert bm25_scores([], "anything") == []


def test_bm25_scores_query_matching_nothing_yields_all_zeros() -> None:
    corpus = ["Java and Spring Boot", "MySQL and AWS"]
    scores = bm25_scores(corpus, "zzzzqqqq unrelatedtoken")
    assert scores == [0.0, 0.0]


def test_bm25_scores_ranks_the_matching_document_highest() -> None:
    corpus = [
        "Associate Backend Engineer Deloitte",
        "Bachelor's degree in Computer Science or equivalent experience.",
        "Java and Spring Boot 3+ years. MySQL. Docker and Kubernetes.",
    ]
    scores = bm25_scores(corpus, "Docker and Kubernetes")
    best = max(range(len(scores)), key=lambda i: scores[i])
    assert best == 2
    assert scores[2] > scores[0]
    assert scores[2] > scores[1]
