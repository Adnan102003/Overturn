"""Developer Integration APIs & API credential management for external RAG systems."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.config import Settings
from apps.api.dependencies import (
    IntegrationContext,
    WorkspaceContext,
    ensure_permission,
    get_adapters,
    get_db,
    get_integration_context,
    get_settings,
    require_workspace_access,
)
from packages.claims.extractor import persist_claims_for_answer
from packages.core.adapters.factory import AdapterBundle
from packages.core.ids import generate_api_key, utc_now
from packages.core.models import (
    Alert,
    Answer,
    AnswerVersion,
    ApiCredential,
    Claim,
    Document,
    IdempotencyKey,
    Question,
)
from packages.defeaters.index import index_defeaters_for_claim
from packages.ingestion.pipeline import ingest_document_content
from packages.monitoring.pipeline import monitor_incoming_document
from packages.security.audit import write_audit_log
from packages.security.passwords import hash_opaque_token
from packages.security.sanitize import sha256_text
from packages.verifier.engine import verify_evidence_against_claim

router = APIRouter(tags=["Developer Integrations"])


class ApiKeyCreateRequest(BaseModel):
    name: str
    scopes: list[str] = ["ingest", "answers", "claims", "defeaters", "events", "alerts", "verify"]


class ExternalAnswerRequest(BaseModel):
    question: str
    answer: str
    external_ref_id: str | None = None
    source_system: str = "external_rag"
    citations: list[dict[str, Any]] = []
    compile_defeaters: bool = True


class ExternalClaimRequest(BaseModel):
    answer_id: str
    text: str
    entity: str | None = None
    attribute: str | None = None
    value: str | None = None
    scope: str | None = None
    is_negated_or_absence: bool = False


class ExternalDocEventRequest(BaseModel):
    title: str
    filename: str = "external_update.txt"
    content: str
    source_authority: float = 0.8
    source_type: str = "policy"
    jurisdiction: str | None = "global"


class DirectVerifyRequest(BaseModel):
    claim_text: str
    evidence_text: str
    original_authority: float = 0.7
    new_authority: float = 0.7
    original_jurisdiction: str | None = None
    new_jurisdiction: str | None = None


# ---- API Key Management ----

@router.get("/api/v1/workspaces/{workspace_id}/api-keys")
def list_api_keys(ctx: WorkspaceContext = Depends(require_workspace_access), db: Session = Depends(get_db)):
    ensure_permission(ctx, "integrations:manage")
    keys = db.execute(select(ApiCredential).where(ApiCredential.workspace_id == ctx.workspace.id)).scalars().all()
    return {
        "items": [
            {
                "id": k.id,
                "name": k.name,
                "key_prefix": k.key_prefix,
                "scopes": k.scopes_json or [],
                "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
                "revoked_at": k.revoked_at.isoformat() if k.revoked_at else None,
                "created_at": k.created_at.isoformat(),
            }
            for k in keys
        ]
    }


@router.post("/api/v1/workspaces/{workspace_id}/api-keys", status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: ApiKeyCreateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "integrations:manage")
    raw_key = generate_api_key("ovt")
    cred = ApiCredential(
        workspace_id=ctx.workspace.id,
        name=payload.name.strip()[:120],
        key_prefix=raw_key[:12],
        key_hash=hash_opaque_token(raw_key),
        scopes_json=payload.scopes,
        created_by=ctx.user.id,
    )
    db.add(cred)
    db.flush()
    write_audit_log(
        db=db,
        action="api_key.created",
        resource_type="api_credential",
        resource_id=cred.id,
        workspace_id=ctx.workspace.id,
        actor_user_id=ctx.user.id,
        details={"name": cred.name, "prefix": cred.key_prefix},
    )
    # Return raw key ONCE upon creation
    return {"id": cred.id, "name": cred.name, "api_key": raw_key, "key_prefix": cred.key_prefix}


@router.delete("/api/v1/workspaces/{workspace_id}/api-keys/{key_id}")
def revoke_api_key(
    key_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "integrations:manage")
    cred = db.get(ApiCredential, key_id)
    if not cred or cred.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="API key not found.")
    cred.revoked_at = utc_now()
    return {"status": "revoked", "id": cred.id}


# ---- External Integration Layer (/api/v1/integrations/*) ----

@router.post("/api/v1/integrations/answers", status_code=status.HTTP_201_CREATED)
def register_external_answer(
    payload: ExternalAnswerRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ictx: IntegrationContext = Depends(get_integration_context),
    db: Session = Depends(get_db),
    adapters: AdapterBundle = Depends(get_adapters),
):
    if idempotency_key:
        cached = db.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.workspace_id == ictx.workspace_id,
                IdempotencyKey.key == idempotency_key,
            )
        ).scalar_one_or_none()
        if cached:
            return cached.response_json

    q = Question(
        workspace_id=ictx.workspace_id,
        text=payload.question,
        normalized_text=payload.question.lower(),
        embedding_json=adapters.embedding.embed_one(payload.question),
    )
    db.add(q)
    db.flush()
    ans = Answer(
        workspace_id=ictx.workspace_id,
        question_id=q.id,
        text=payload.answer,
        original_text=payload.answer,
        citations_json=payload.citations,
        lifecycle_state="ACTIVE",
        is_watched=True,
        operating_mode=adapters.operating_mode,
        model_name=adapters.llm.metadata.model_name,
        source_system=payload.source_system,
        external_ref_id=payload.external_ref_id,
    )
    db.add(ans)
    db.flush()
    db.add(
        AnswerVersion(
            answer_id=ans.id,
            workspace_id=ictx.workspace_id,
            version_number=1,
            text=payload.answer,
            citations_json=payload.citations,
            change_reason="Registered via external integration API",
            status="approved",
        )
    )
    claims = persist_claims_for_answer(db, ictx.workspace_id, ans, adapters.embedding, adapters.llm)
    defeater_count = 0
    if payload.compile_defeaters:
        for cl in claims:
            defeater_count += len(index_defeaters_for_claim(db, ictx.workspace_id, cl, adapters.embedding, adapters.llm))

    resp = {
        "answer_id": ans.id,
        "question_id": q.id,
        "external_ref_id": ans.external_ref_id,
        "claims_extracted": len(claims),
        "defeaters_compiled": defeater_count,
    }
    if idempotency_key:
        db.add(
            IdempotencyKey(
                workspace_id=ictx.workspace_id,
                key=idempotency_key,
                request_hash=sha256_text(payload.model_dump_json()),
                response_status=201,
                response_json=resp,
            )
        )
    return resp


@router.post("/api/v1/integrations/claims", status_code=status.HTTP_201_CREATED)
def register_external_claim(
    payload: ExternalClaimRequest,
    ictx: IntegrationContext = Depends(get_integration_context),
    db: Session = Depends(get_db),
    adapters: AdapterBundle = Depends(get_adapters),
):
    ans = db.get(Answer, payload.answer_id)
    if not ans or ans.workspace_id != ictx.workspace_id:
        raise HTTPException(status_code=404, detail="Answer not found in workspace.")
    cl = Claim(
        workspace_id=ictx.workspace_id,
        answer_id=ans.id,
        text=payload.text,
        normalized_text=payload.text.lower(),
        entity=payload.entity,
        attribute=payload.attribute,
        value=payload.value,
        scope=payload.scope,
        is_negated_or_absence=payload.is_negated_or_absence,
        embedding_json=adapters.embedding.embed_one(payload.text),
    )
    db.add(cl)
    db.flush()
    defs = index_defeaters_for_claim(db, ictx.workspace_id, cl, adapters.embedding, adapters.llm)
    return {"claim_id": cl.id, "defeaters_compiled": len(defs)}


@router.post("/api/v1/integrations/events/document-updated", status_code=status.HTTP_201_CREATED)
def ingest_document_update_event(
    payload: ExternalDocEventRequest,
    ictx: IntegrationContext = Depends(get_integration_context),
    db: Session = Depends(get_db),
    adapters: AdapterBundle = Depends(get_adapters),
    settings: Settings = Depends(get_settings),
):
    ing = ingest_document_content(
        db=db,
        workspace_id=ictx.workspace_id,
        title=payload.title,
        filename=payload.filename,
        raw_bytes=payload.content.encode("utf-8"),
        embedding_adapter=adapters.embedding,
        source_authority=payload.source_authority,
        source_type=payload.source_type,
        jurisdiction=payload.jurisdiction,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    mon = monitor_incoming_document(
        db=db,
        workspace_id=ictx.workspace_id,
        document=ing.document,
        chunks=ing.chunks,
        adapters=adapters,
        budget_per_chunk=settings.reverse_budget_per_chunk,
        non_hit_audit_rate=settings.non_hit_audit_rate,
        max_propagation_depth=settings.max_propagation_depth,
        max_alerts_per_doc=settings.alert_rate_limit_per_doc,
    )
    return {
        "document_id": ing.document.id,
        "chunks_processed": mon.chunks_processed,
        "candidates_retrieved": mon.candidates_retrieved,
        "verifications_run": mon.verifications_run,
        "alerts_created": mon.alerts_created,
        "alert_ids": mon.alert_ids,
        "verdicts": mon.verdicts_breakdown,
    }


@router.post("/api/v1/integrations/verify")
def verify_pair(
    payload: DirectVerifyRequest,
    ictx: IntegrationContext = Depends(get_integration_context),
    adapters: AdapterBundle = Depends(get_adapters),
):
    outcome = verify_evidence_against_claim(
        claim_text=payload.claim_text,
        evidence_text=payload.evidence_text,
        nli_adapter=adapters.nli,
        llm_adapter=adapters.llm,
        original_authority=payload.original_authority,
        new_authority=payload.new_authority,
        original_jurisdiction=payload.original_jurisdiction,
        new_jurisdiction=payload.new_jurisdiction,
    )
    return {
        "verdict": outcome.verdict,
        "confidence": outcome.confidence,
        "defeater_type_matched": outcome.defeater_type_matched,
        "nli_score": outcome.nli_score,
        "explanation": outcome.explanation,
        "authority_comparison": outcome.authority_comparison,
        "scope_comparison": outcome.scope_comparison,
        "verifier_model": outcome.verifier_model,
    }


@router.get("/api/v1/integrations/alerts")
def get_integration_alerts(
    ictx: IntegrationContext = Depends(get_integration_context),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Alert).where(Alert.workspace_id == ictx.workspace_id).order_by(Alert.created_at.desc()).limit(100)
    ).scalars().all()
    return {
        "items": [
            {
                "id": a.id,
                "answer_id": a.answer_id,
                "claim_id": a.claim_id,
                "document_id": a.document_id,
                "title": a.title,
                "verdict": a.verdict,
                "severity": a.severity,
                "status": a.status,
                "confidence": a.confidence,
                "explanation": a.explanation,
                "proposed_revision_text": a.proposed_revision_text,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }
