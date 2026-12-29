"""Claim explorer, provenance, dependencies, and dependency graph visualization endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.dependencies import WorkspaceContext, ensure_permission, get_db, require_workspace_access
from packages.claims.graph import build_dependency_graph_payload
from packages.core.models import Claim, ClaimDependency, ClaimEvidence, Defeater, Document, ImpactEvent

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/claims", tags=["Claims & Graph"])


class DependencyCreateRequest(BaseModel):
    source_claim_id: str
    dependent_claim_id: str
    relation_type: str = "supports"
    weight: float = 1.0


@router.get("")
def list_claims(
    state: str | None = Query(default=None),
    entity: str | None = Query(default=None),
    search: str | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    stmt = select(Claim).where(Claim.workspace_id == ctx.workspace.id)
    if state:
        stmt = stmt.where(Claim.state == state.upper())
    if entity:
        stmt = stmt.where(Claim.entity.ilike(f"%{entity}%"))
    claims = db.execute(stmt.order_by(Claim.created_at.desc())).scalars().all()
    if search:
        s = search.lower()
        claims = [c for c in claims if s in c.text.lower() or s in (c.entity or "").lower() or s in (c.attribute or "").lower()]
    return {
        "items": [
            {
                "id": c.id,
                "answer_id": c.answer_id,
                "text": c.text,
                "entity": c.entity,
                "attribute": c.attribute,
                "value": c.value,
                "scope": c.scope,
                "temporal_info": c.temporal_info,
                "is_negated_or_absence": c.is_negated_or_absence,
                "state": c.state,
                "confidence": c.confidence,
                "uncertainty_note": c.uncertainty_note,
                "created_at": c.created_at.isoformat(),
            }
            for c in claims
        ]
    }


@router.get("/graph")
def get_dependency_graph(ctx: WorkspaceContext = Depends(require_workspace_access), db: Session = Depends(get_db)):
    return build_dependency_graph_payload(db, ctx.workspace.id)


@router.get("/{claim_id}")
def get_claim_detail(
    claim_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    c = db.get(Claim, claim_id)
    if not c or c.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Claim not found.")
    evidences = db.execute(select(ClaimEvidence).where(ClaimEvidence.claim_id == c.id)).scalars().all()
    defeaters = db.execute(select(Defeater).where(Defeater.claim_id == c.id)).scalars().all()
    impacts = db.execute(
        select(ImpactEvent).where(ImpactEvent.affected_claim_id == c.id).order_by(ImpactEvent.created_at.desc())
    ).scalars().all()
    return {
        "claim": {
            "id": c.id,
            "answer_id": c.answer_id,
            "text": c.text,
            "entity": c.entity,
            "attribute": c.attribute,
            "value": c.value,
            "scope": c.scope,
            "temporal_info": c.temporal_info,
            "is_negated_or_absence": c.is_negated_or_absence,
            "state": c.state,
            "confidence": c.confidence,
            "uncertainty_note": c.uncertainty_note,
        },
        "evidence": [
            {
                "id": e.id,
                "document_id": e.document_id,
                "document_title": db.get(Document, e.document_id).title if db.get(Document, e.document_id) else "Unknown",
                "document_version": e.document_version,
                "quote_text": e.quote_text,
                "support_score": e.support_score,
            }
            for e in evidences
        ],
        "defeaters": [
            {
                "id": d.id,
                "defeater_type": d.defeater_type,
                "condition_text": d.condition_text,
                "hypothetical_evidence": d.hypothetical_evidence,
                "keywords": d.keywords_json or [],
                "priority": d.priority,
            }
            for d in defeaters
        ],
        "impacts": [
            {
                "id": imp.id,
                "trigger_document_id": imp.trigger_document_id,
                "propagation_depth": imp.propagation_depth,
                "severity": imp.severity,
                "previous_state": imp.previous_state,
                "new_state": imp.new_state,
                "reason": imp.reason,
                "created_at": imp.created_at.isoformat(),
            }
            for imp in impacts
        ],
    }


@router.post("/dependencies", status_code=status.HTTP_201_CREATED)
def add_dependency(
    payload: DependencyCreateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "answers:write")
    if payload.source_claim_id == payload.dependent_claim_id:
        raise HTTPException(status_code=400, detail="A claim cannot depend on itself.")
    src = db.get(Claim, payload.source_claim_id)
    dep = db.get(Claim, payload.dependent_claim_id)
    if not src or not dep or src.workspace_id != ctx.workspace.id or dep.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="One or both claims not found in this workspace.")
    edge = ClaimDependency(
        workspace_id=ctx.workspace.id,
        source_claim_id=src.id,
        dependent_claim_id=dep.id,
        dependent_answer_id=dep.answer_id,
        relation_type=payload.relation_type,
        weight=payload.weight,
    )
    db.add(edge)
    db.flush()
    return {"id": edge.id, "source": src.id, "target": dep.id, "relation_type": edge.relation_type}
