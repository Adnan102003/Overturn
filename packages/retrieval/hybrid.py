"""Permission-aware hybrid RAG retrieval (BM25 + vector cosine + RRF + lightweight reranking)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.adapters.base import EmbeddingAdapter
from packages.core.adapters.deterministic import tokenize
from packages.core.models import ChunkEmbedding, Document, DocumentChunk, User
from packages.retrieval.lexical import bm25_scores
from packages.retrieval.vector import cosine_similarity
from packages.security.permissions import can_user_read_document


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_title: str
    document_version: int
    filename: str
    text: str
    char_start: int
    char_end: int
    source_authority: float
    bm25_score: float
    semantic_score: float
    hybrid_score: float
    metadata: dict[str, Any] = field(default_factory=dict)


def hybrid_retrieve(
    db: Session,
    workspace_id: str,
    query: str,
    embedding_adapter: EmbeddingAdapter,
    user: User | None = None,
    user_role: str = "viewer",
    top_k: int = 6,
    collection_id: str | None = None,
    document_ids: list[str] | None = None,
    min_authority: float = 0.0,
) -> tuple[list[RetrievedChunk], dict[str, Any]]:
    doc_stmt = select(Document).where(
        Document.workspace_id == workspace_id,
        Document.is_archived.is_(False),
        Document.status == "indexed",
        Document.source_authority >= min_authority,
    )
    if collection_id:
        doc_stmt = doc_stmt.where(Document.collection_id == collection_id)
    if document_ids:
        doc_stmt = doc_stmt.where(Document.id.in_(document_ids))

    all_docs = db.execute(doc_stmt).scalars().all()
    permitted_docs = {d.id: d for d in all_docs if can_user_read_document(db, user, user_role, d)}
    if not permitted_docs:
        return [], {"total_docs_scanned": len(all_docs), "permitted_docs": 0, "candidates_scored": 0}

    chunks = db.execute(
        select(DocumentChunk).where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.document_id.in_(list(permitted_docs.keys())),
            DocumentChunk.is_active.is_(True),
        )
    ).scalars().all()
    if not chunks:
        return [], {"total_docs_scanned": len(all_docs), "permitted_docs": len(permitted_docs), "candidates_scored": 0}

    q_tokens = tokenize(query)
    docs_tokens = [c.tokens_json or tokenize(c.text) for c in chunks]
    lex_scores = bm25_scores(q_tokens, docs_tokens)

    q_vec = embedding_adapter.embed_one(query)
    chunk_ids = [c.id for c in chunks]
    embeddings = {
        emb.chunk_id: emb.vector_json
        for emb in db.execute(
            select(ChunkEmbedding).where(
                ChunkEmbedding.chunk_id.in_(chunk_ids),
                ChunkEmbedding.model_name == embedding_adapter.metadata.model_name,
            )
        ).scalars().all()
    }
    sem_scores = [cosine_similarity(q_vec, embeddings.get(c.id, [])) for c in chunks]

    # Normalize & compute Reciprocal Rank Fusion (RRF) + authority tie-breaker
    n = len(chunks)
    lex_rank = {idx: r + 1 for r, idx in enumerate(sorted(range(n), key=lambda i: lex_scores[i], reverse=True))}
    sem_rank = {idx: r + 1 for r, idx in enumerate(sorted(range(n), key=lambda i: sem_scores[i], reverse=True))}
    max_lex = max(lex_scores) if max(lex_scores, default=0.0) > 0 else 1.0

    results: list[RetrievedChunk] = []
    for i, c in enumerate(chunks):
        doc = permitted_docs[c.document_id]
        rrf = (1.0 / (60.0 + lex_rank[i])) + (1.0 / (60.0 + sem_rank[i]))
        norm_lex = lex_scores[i] / max_lex
        sem = max(0.0, sem_scores[i])
        combined = 0.45 * sem + 0.35 * norm_lex + 0.15 * (rrf * 30.0) + 0.05 * doc.source_authority
        if combined <= 0.02 and norm_lex == 0.0 and sem <= 0.02:
            continue
        results.append(
            RetrievedChunk(
                chunk_id=c.id,
                document_id=doc.id,
                document_title=doc.title,
                document_version=c.version_number,
                filename=doc.filename,
                text=c.text,
                char_start=c.char_start,
                char_end=c.char_end,
                source_authority=doc.source_authority,
                bm25_score=round(lex_scores[i], 4),
                semantic_score=round(sem_scores[i], 4),
                hybrid_score=round(combined, 4),
                metadata={
                    "jurisdiction": doc.jurisdiction,
                    "source_type": doc.source_type,
                    "effective_at": doc.effective_at.isoformat() if doc.effective_at else None,
                },
            )
        )

    results.sort(key=lambda r: r.hybrid_score, reverse=True)
    top = results[: max(1, top_k)]
    diagnostics = {
        "total_docs_scanned": len(all_docs),
        "permitted_docs": len(permitted_docs),
        "candidates_scored": len(chunks),
        "returned": len(top),
        "embedding_model": embedding_adapter.metadata.model_name,
        "query_tokens": q_tokens,
    }
    return top, diagnostics
