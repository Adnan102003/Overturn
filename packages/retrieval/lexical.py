"""BM25Okapi lexical scorer for retrieval and research baselines."""

from __future__ import annotations

import math
from collections import Counter

from packages.core.adapters.deterministic import stem_simple, tokenize


def bm25_scores(
    query_tokens: list[str],
    docs_tokens: list[list[str]],
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    n_docs = len(docs_tokens)
    if n_docs == 0 or not query_tokens:
        return [0.0] * n_docs

    q_stems = [stem_simple(t) for t in query_tokens]
    doc_stems = [[stem_simple(t) for t in toks] for toks in docs_tokens]
    avgdl = sum(len(d) for d in doc_stems) / max(1, n_docs)

    df: Counter[str] = Counter()
    for d in doc_stems:
        for term in set(d):
            df[term] += 1

    scores: list[float] = []
    for d in doc_stems:
        dl = len(d)
        tf = Counter(d)
        score = 0.0
        for q in q_stems:
            freq = tf.get(q, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[q] + 0.5) / (df[q] + 0.5))
            denom = freq + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
            score += idf * (freq * (k1 + 1.0)) / max(1e-9, denom)
        scores.append(score)
    return scores


def lexical_overlap_score(text_a: str, text_b: str) -> float:
    a = {stem_simple(t) for t in tokenize(text_a)}
    b = {stem_simple(t) for t in tokenize(text_b)}
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
