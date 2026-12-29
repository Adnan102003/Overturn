"""Defeater Index persistence, embedding, versioning, and deduplication."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.adapters.base import EmbeddingAdapter, LLMAdapter
from packages.core.models import Claim, Defeater, DefeaterEmbedding, DefeaterVersion
from packages.defeaters.compiler import compile_defeaters_for_claim
from packages.retrieval.fts5 import index_defeater_fts


def index_defeaters_for_claim(
    db: Session,
    workspace_id: str,
    claim: Claim,
    embedding_adapter: EmbeddingAdapter,
    llm_adapter: LLMAdapter | None = None,
    force_recompile: bool = False,
) -> list[Defeater]:
    compiled = compile_defeaters_for_claim(
        claim_text=claim.text,
        entity=claim.entity,
        attribute=claim.attribute,
        value=claim.value,
        scope=claim.scope,
        is_negated_or_absence=claim.is_negated_or_absence,
        llm_adapter=llm_adapter,
    )
    if not compiled:
        return []

    existing = {
        d.content_hash: d
        for d in db.execute(
            select(Defeater).where(
                Defeater.workspace_id == workspace_id,
                Defeater.claim_id == claim.id,
            )
        ).scalars().all()
    }

    to_embed: list[Defeater] = []
    results: list[Defeater] = []
    for cd in compiled:
        if cd.content_hash in existing and not force_recompile:
            results.append(existing[cd.content_hash])
            continue
        if cd.content_hash in existing and force_recompile:
            d = existing[cd.content_hash]
            d.version_number += 1
            d.condition_text = cd.condition_text
            d.hypothetical_evidence = cd.hypothetical_evidence
            d.keywords_json = cd.keywords
            d.searchable_text = cd.searchable_text
            d.priority = cd.priority
            d.compiler_model = cd.compiler_model
            d.compilation_cost_json = cd.compilation_cost
        else:
            d = Defeater(
                workspace_id=workspace_id,
                claim_id=claim.id,
                answer_id=claim.answer_id,
                defeater_type=cd.defeater_type,
                condition_text=cd.condition_text,
                hypothetical_evidence=cd.hypothetical_evidence,
                entity_key=cd.entity_key,
                attribute_key=cd.attribute_key,
                scope_key=cd.scope_key,
                keywords_json=cd.keywords,
                searchable_text=cd.searchable_text,
                priority=cd.priority,
                version_number=1,
                content_hash=cd.content_hash,
                is_active=True,
                is_hypothetical=True,
                compiler_model=cd.compiler_model,
                compilation_cost_json=cd.compilation_cost,
            )
            db.add(d)
            db.flush()

        db.add(
            DefeaterVersion(
                defeater_id=d.id,
                workspace_id=workspace_id,
                version_number=d.version_number,
                condition_text=d.condition_text,
                hypothetical_evidence=d.hypothetical_evidence,
                keywords_json=d.keywords_json,
                change_reason="Recompiled" if force_recompile else "Initial compilation",
            )
        )
        to_embed.append(d)
        results.append(d)

    if to_embed:
        for d in to_embed:
            index_defeater_fts(db, d.id, workspace_id, claim.id, d.defeater_type, d.searchable_text)
        vectors = embedding_adapter.embed([d.searchable_text for d in to_embed])
        model_name = embedding_adapter.metadata.model_name
        for d, vec in zip(to_embed, vectors):
            existing_emb = db.execute(
                select(DefeaterEmbedding).where(
                    DefeaterEmbedding.defeater_id == d.id,
                    DefeaterEmbedding.model_name == model_name,
                )
            ).scalar_one_or_none()
            if existing_emb:
                existing_emb.vector_json = vec
                existing_emb.dimension = len(vec)
            else:
                db.add(
                    DefeaterEmbedding(
                        workspace_id=workspace_id,
                        defeater_id=d.id,
                        model_name=model_name,
                        dimension=len(vec),
                        vector_json=vec,
                    )
                )
    db.flush()
    return results
