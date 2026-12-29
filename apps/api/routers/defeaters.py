"""Defeater Index explorer, compilation trigger, and non-hit audit endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.dependencies import (
    WorkspaceContext,
    ensure_permission,
    get_adapters,
    get_db,
    require_workspace_access,
)
from packages.core.adapters.factory import AdapterBundle
from packages.core.models import Claim, Defeater, NonHitAudit
from packages.defeaters.index import index_defeaters_for_claim
from research.benchmarks.metrics import hypergeometric_zero_miss_upper_bound

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/defeaters", tags=["Defeater Index"])


class AuditReviewRequest(BaseModel):
    was_missed_defeat: bool
    notes: str = ""


@router.get("")
def list_defeaters(
    defeater_type: str | None = Query(default=None),
    entity: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    stmt = select(Defeater).where(Defeater.workspace_id == ctx.workspace.id)
    if defeater_type:
        stmt = stmt.where(Defeater.defeater_type == defeater_type.upper())
    if entity:
        stmt = stmt.where(Defeater.entity_key.ilike(f"%{entity}%"))
    items = db.execute(stmt.order_by(Defeater.priority.desc()).limit(limit)).scalars().all()
    if search:
        s = search.lower()
        items = [
            d
            for d in items
            if s in d.condition_text.lower() or s in d.hypothetical_evidence.lower() or s in d.searchable_text.lower()
        ]
    return {
        "items": [
            {
                "id": d.id,
                "claim_id": d.claim_id,
                "answer_id": d.answer_id,
                "defeater_type": d.defeater_type,
                "condition_text": d.condition_text,
                "hypothetical_evidence": d.hypothetical_evidence,
                "entity_key": d.entity_key,
                "attribute_key": d.attribute_key,
                "scope_key": d.scope_key,
                "keywords": d.keywords_json or [],
                "priority": d.priority,
                "version_number": d.version_number,
                "is_hypothetical": d.is_hypothetical,
                "compiler_model": d.compiler_model,
                "compilation_cost": d.compilation_cost_json or {},
            }
            for d in items
        ]
    }


@router.get("/stats")
def defeater_stats(ctx: WorkspaceContext = Depends(require_workspace_access), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Defeater.defeater_type, func.count(Defeater.id))
        .where(Defeater.workspace_id == ctx.workspace.id)
        .group_by(Defeater.defeater_type)
    ).all()
    by_type = {t: c for t, c in rows}
    audits = db.execute(select(NonHitAudit).where(NonHitAudit.workspace_id == ctx.workspace.id)).scalars().all()
    missed = sum(1 for a in audits if a.was_missed_defeat)
    return {
        "total_defeaters": sum(by_type.values()),
        "by_type": by_type,
        "non_hit_audits_total": len(audits),
        "non_hit_audits_missed": missed,
        "miss_rate_upper_bound_95": (
            hypergeometric_zero_miss_upper_bound(len(audits), 0.95) if (audits and missed == 0) else None
        ),
    }


@router.post("/compile/{claim_id}")
def recompile_claim_defeaters(
    claim_id: str,
    force: bool = Query(default=True),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
    adapters: AdapterBundle = Depends(get_adapters),
):
    ensure_permission(ctx, "defeaters:compile")
    claim = db.get(Claim, claim_id)
    if not claim or claim.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Claim not found.")
    defs = index_defeaters_for_claim(
        db=db,
        workspace_id=ctx.workspace.id,
        claim=claim,
        embedding_adapter=adapters.embedding,
        llm_adapter=adapters.llm,
        force_recompile=force,
    )
    return {
        "claim_id": claim.id,
        "compiled_count": len(defs),
        "defeater_ids": [d.id for d in defs],
    }


@router.get("/audits")
def list_non_hit_audits(ctx: WorkspaceContext = Depends(require_workspace_access), db: Session = Depends(get_db)):
    rows = db.execute(
        select(NonHitAudit).where(NonHitAudit.workspace_id == ctx.workspace.id).order_by(NonHitAudit.created_at.desc())
    ).scalars().all()
    return {
        "items": [
            {
                "id": a.id,
                "document_id": a.document_id,
                "chunk_id": a.chunk_id,
                "claim_id": a.claim_id,
                "verifier_verdict": a.verifier_verdict,
                "was_missed_defeat": a.was_missed_defeat,
                "reviewed_by_human": a.reviewed_by_human,
                "notes": a.notes,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


@router.post("/audits/{audit_id}/review")
def review_audit(
    audit_id: str,
    payload: AuditReviewRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "alerts:triage")
    row = db.get(NonHitAudit, audit_id)
    if not row or row.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Audit record not found.")
    row.was_missed_defeat = payload.was_missed_defeat
    row.reviewed_by_human = True
    row.notes = payload.notes
    return {"id": row.id, "was_missed_defeat": row.was_missed_defeat, "reviewed_by_human": True}
