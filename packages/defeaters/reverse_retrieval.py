"""Reverse Retrieval Engine: incoming document chunk -> candidate affected claims via Defeater Index."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.adapters.base import EmbeddingAdapter
from packages.core.adapters.deterministic import stem_simple, tokenize
from packages.core.models import (
    Answer,
    Claim,
    Defeater,
    DefeaterEmbedding,
    Document,
    DocumentChunk,
    MatchingCandidate,
    NonHitAudit,
)
from packages.retrieval.lexical import bm25_scores
from packages.retrieval.vector import cosine_similarity


@dataclass
class ReverseMatchResult:
    candidates: list[MatchingCandidate]
    non_hit_claim_ids: list[str]
    audited_non_hits: list[NonHitAudit]
    diagnostics: dict[str, Any] = field(default_factory=dict)


def _entity_attribute_match_score(chunk_text: str, chunk_stems: set[str], defeater: Defeater) -> float:
    low = chunk_text.lower()
    score = 0.0
    if defeater.entity_key:
        ek_toks = [stem_simple(t) for t in tokenize(defeater.entity_key)]
        if defeater.entity_key in low:
            score += 0.55
        elif ek_toks and any(t in chunk_stems for t in ek_toks):
            score += 0.35
    if defeater.attribute_key:
        ak_toks = [stem_simple(t) for t in tokenize(defeater.attribute_key)]
        if defeater.attribute_key in low:
            score += 0.45
        elif ak_toks and any(t in chunk_stems for t in ak_toks):
            score += 0.30
    return min(1.0, score)


def reverse_retrieve_for_chunk(
    db: Session,
    workspace_id: str,
    document: Document,
    chunk: DocumentChunk,
    embedding_adapter: EmbeddingAdapter,
    budget_per_chunk: int = 15,
    min_score_threshold: float = 0.18,
    non_hit_audit_rate: float = 0.05,
    random_seed: int | None = None,
) -> ReverseMatchResult:
    t0 = time.perf_counter()

    # Load active defeaters for watched, non-archived answers in this workspace
    defeaters = db.execute(
        select(Defeater)
        .join(Answer, Defeater.answer_id == Answer.id)
        .join(Claim, Defeater.claim_id == Claim.id)
        .where(
            Defeater.workspace_id == workspace_id,
            Defeater.is_active.is_(True),
            Answer.is_watched.is_(True),
            Claim.state != "ARCHIVED",
        )
    ).scalars().all()

    if not defeaters:
        return ReverseMatchResult(
            candidates=[],
            non_hit_claim_ids=[],
            audited_non_hits=[],
            diagnostics={"defeaters_scanned": 0, "latency_ms": 0.0},
        )

    chunk_vec = embedding_adapter.embed_one(chunk.text)
    model_name = embedding_adapter.metadata.model_name
    def_ids = [d.id for d in defeaters]
    emb_map = {
        e.defeater_id: e.vector_json
        for e in db.execute(
            select(DefeaterEmbedding).where(
                DefeaterEmbedding.defeater_id.in_(def_ids),
                DefeaterEmbedding.model_name == model_name,
            )
        ).scalars().all()
    }

    chunk_tokens = chunk.tokens_json or tokenize(chunk.text)
    chunk_stems = {stem_simple(t) for t in chunk_tokens}
    def_tokens_list = [tokenize(d.searchable_text) for d in defeaters]
    bm25_raw = bm25_scores(chunk_tokens, def_tokens_list)
    max_bm25 = max(bm25_raw) if max(bm25_raw, default=0.0) > 0 else 1.0

    # Score every defeater, then deduplicate to keep best defeater per claim
    best_per_claim: dict[str, tuple[float, float, float, float, Defeater, dict[str, Any]]] = {}
    all_claim_ids: set[str] = set()

    for idx, d in enumerate(defeaters):
        all_claim_ids.add(d.claim_id)
        sem = max(0.0, cosine_similarity(chunk_vec, emb_map.get(d.id, [])))
        lex = bm25_raw[idx] / max_bm25 if max_bm25 > 0 else 0.0
        ent = _entity_attribute_match_score(chunk.text, chunk_stems, d)
        kw_hits = [kw for kw in (d.keywords_json or []) if stem_simple(kw) in chunk_stems]
        kw_bonus = min(0.25, 0.05 * len(kw_hits))

        # Hybrid score weighting: semantic + lexical + entity/attr + trigger keywords + defeater priority
        hybrid = (0.42 * sem + 0.25 * lex + 0.23 * ent + kw_bonus) * (0.75 + 0.25 * d.priority)
        signals = {
            "defeater_type": d.defeater_type,
            "keyword_hits": kw_hits[:10],
            "entity_matched": bool(d.entity_key and d.entity_key in chunk.text.lower()),
            "attribute_matched": bool(d.attribute_key and d.attribute_key in chunk.text.lower()),
        }
        prev = best_per_claim.get(d.claim_id)
        if prev is None or hybrid > prev[3]:
            best_per_claim[d.claim_id] = (sem, lex, ent, hybrid, d, signals)

    ranked = sorted(best_per_claim.values(), key=lambda x: x[3], reverse=True)
    qualifying = [item for item in ranked if item[3] >= min_score_threshold]
    selected = qualifying[: max(1, budget_per_chunk)]
    skipped = qualifying[max(1, budget_per_chunk) :]

    candidates: list[MatchingCandidate] = []
    matched_claim_ids: set[str] = set()

    for rank_pos, (sem, lex, ent, hybrid, d, signals) in enumerate(selected, start=1):
        matched_claim_ids.add(d.claim_id)
        mc = MatchingCandidate(
            workspace_id=workspace_id,
            document_id=document.id,
            chunk_id=chunk.id,
            defeater_id=d.id,
            claim_id=d.claim_id,
            answer_id=d.answer_id,
            semantic_score=round(sem, 4),
            lexical_score=round(lex, 4),
            entity_score=round(ent, 4),
            hybrid_score=round(hybrid, 4),
            rank_position=rank_pos,
            matched_signals_json=signals,
            status="pending",
        )
        db.add(mc)
        candidates.append(mc)

    for rank_pos, (sem, lex, ent, hybrid, d, signals) in enumerate(skipped, start=len(selected) + 1):
        mc = MatchingCandidate(
            workspace_id=workspace_id,
            document_id=document.id,
            chunk_id=chunk.id,
            defeater_id=d.id,
            claim_id=d.claim_id,
            answer_id=d.answer_id,
            semantic_score=round(sem, 4),
            lexical_score=round(lex, 4),
            entity_score=round(ent, 4),
            hybrid_score=round(hybrid, 4),
            rank_position=rank_pos,
            matched_signals_json=signals,
            status="skipped_budget",
        )
        db.add(mc)

    # Random audit of non-hit pairs (from Section 7 of the research PDF)
    non_hit_ids = sorted(all_claim_ids - matched_claim_ids)
    audited: list[NonHitAudit] = []
    if non_hit_ids and non_hit_audit_rate > 0:
        rng = random.Random(random_seed)
        if rng.random() < min(1.0, non_hit_audit_rate):
            pick = rng.choice(non_hit_ids)
            audit_row = NonHitAudit(
                workspace_id=workspace_id,
                document_id=document.id,
                chunk_id=chunk.id,
                claim_id=pick,
                verifier_verdict="UNRELATED",
                was_missed_defeat=False,
                reviewed_by_human=False,
                notes="Automatically sampled non-hit pair for miss-rate auditing.",
            )
            db.add(audit_row)
            audited.append(audit_row)

    db.flush()
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)
    return ReverseMatchResult(
        candidates=candidates,
        non_hit_claim_ids=non_hit_ids,
        audited_non_hits=audited,
        diagnostics={
            "defeaters_scanned": len(defeaters),
            "unique_claims_scored": len(all_claim_ids),
            "qualifying_claims": len(qualifying),
            "selected_within_budget": len(selected),
            "skipped_due_to_budget": len(skipped),
            "latency_ms": elapsed_ms,
        },
    )
