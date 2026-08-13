"""Lexical (BM25) ranking, the keyword half of hybrid retrieval.

Dense embeddings blur exact tokens: a bare skills list scores lower against
an abstract question than generic prose does. BM25 recovers those exact-token
matches, and reciprocal-rank fusion combines the two rankings.
"""
from __future__ import annotations

import re
from typing import Sequence

_TOKEN = re.compile(r"[a-z0-9+#.]+")

# Deliberately small: only words that carry no retrieval signal in this
# domain. Aggressive stopword lists remove terms like "experience" and
# "requirements" that genuinely matter in resume and job-description text.
_STOPWORDS = frozenset(
    """a an the of to in on for with and or is are was were be been being
    do does did i my me you your it its this that these those from as at by
    which what who whom whose how when where why""".split()
)


def tokenize(text: str) -> list[str]:
    """Lowercase, split on non-word characters, drop stopwords.

    Keeps +, #, and . inside tokens so "c++", "c#", and "node.js" survive.
    """
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOPWORDS]


def bm25_scores(corpus: Sequence[str], query: str) -> list[float]:
    """Score every document in the corpus against the query. Higher is better.

    Returns all zeros when the corpus is empty or no query term appears,
    which the caller treats as "the lexical ranker found nothing".
    """
    if not corpus:
        return []

    query_tokens = tokenize(query)
    if not query_tokens:
        return [0.0] * len(corpus)

    from rank_bm25 import BM25Okapi

    tokenized = [tokenize(document) or ["\x00empty"] for document in corpus]
    return [float(score) for score in BM25Okapi(tokenized).get_scores(query_tokens)]
