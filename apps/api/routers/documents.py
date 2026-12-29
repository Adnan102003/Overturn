"""Knowledge base management, document uploads, versioning, permissions, and ingestion triggers."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.config import Settings
from apps.api.dependencies import (
    WorkspaceContext,
    ensure_permission,
    get_adapters,
    get_db,
    get_settings,
    require_workspace_access,
)
from apps.api.services.worker import enqueue_job
from packages.core.adapters.factory import AdapterBundle
from packages.core.models import Collection, Document, DocumentChunk, DocumentPermission, DocumentVersion
from packages.ingestion.pipeline import ingest_document_content
from packages.monitoring.pipeline import monitor_incoming_document
from packages.security.audit import write_audit_log
from packages.security.permissions import can_user_read_document
from packages.security.sanitize import resolve_safe_storage_path, sanitize_filename, validate_upload_file

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}", tags=["Documents"])


class CollectionCreateRequest(BaseModel):
    name: str
    description: str = ""


class PermissionGrantRequest(BaseModel):
    principal_type: str  # user | role
    principal_id: str
    can_read: bool = True
    can_write: bool = False


class DocumentTextUploadRequest(BaseModel):
    title: str
    filename: str = "document.txt"
    content: str
    collection_id: str | None = None
    source_authority: float = 0.7
    source_type: str = "policy"
    jurisdiction: str | None = "global"
    effective_at: str | None = None
    published_at: str | None = None
    access_level: str = "workspace"
    run_monitoring: bool = True
    async_monitoring: bool = False
    is_synthetic: bool = False


def _parse_iso(dt_str: str | None) -> datetime | None:
    if not dt_str:
        return None
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except ValueError:
        return None


def _serialize_doc(doc: Document) -> dict[str, Any]:
    return {
        "id": doc.id,
        "workspace_id": doc.workspace_id,
        "collection_id": doc.collection_id,
        "title": doc.title,
        "filename": doc.filename,
        "mime_type": doc.mime_type,
        "file_extension": doc.file_extension,
        "file_size_bytes": doc.file_size_bytes,
        "content_hash": doc.content_hash,
        "status": doc.status,
        "current_version": doc.current_version,
        "source_authority": doc.source_authority,
        "source_type": doc.source_type,
        "jurisdiction": doc.jurisdiction,
        "published_at": doc.published_at.isoformat() if doc.published_at else None,
        "effective_at": doc.effective_at.isoformat() if doc.effective_at else None,
        "access_level": doc.access_level,
        "is_archived": doc.is_archived,
        "is_synthetic": doc.is_synthetic,
        "error_message": doc.error_message,
        "metadata": doc.metadata_json or {},
        "created_at": doc.created_at.isoformat(),
        "updated_at": doc.updated_at.isoformat(),
    }


@router.get("/collections")
def list_collections(ctx: WorkspaceContext = Depends(require_workspace_access), db: Session = Depends(get_db)):
    cols = db.execute(select(Collection).where(Collection.workspace_id == ctx.workspace.id)).scalars().all()
    return {
        "items": [
            {"id": c.id, "name": c.name, "description": c.description, "metadata": c.metadata_json or {}}
            for c in cols
        ]
    }


@router.post("/collections", status_code=status.HTTP_201_CREATED)
def create_collection(
    payload: CollectionCreateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "documents:write")
    c = Collection(workspace_id=ctx.workspace.id, name=payload.name.strip(), description=payload.description.strip())
    db.add(c)
    db.flush()
    return {"id": c.id, "name": c.name, "description": c.description}


@router.get("/documents")
def list_documents(
    search: str | None = Query(default=None),
    collection_id: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    stmt = select(Document).where(Document.workspace_id == ctx.workspace.id)
    if not include_archived:
        stmt = stmt.where(Document.is_archived.is_(False))
    if collection_id:
        stmt = stmt.where(Document.collection_id == collection_id)
    stmt = stmt.order_by(Document.created_at.desc())
    docs = db.execute(stmt).scalars().all()
    permitted = [d for d in docs if can_user_read_document(db, ctx.user, ctx.role, d)]
    if search:
        s = search.lower()
        permitted = [d for d in permitted if s in d.title.lower() or s in d.filename.lower()]
    total = len(permitted)
    page = permitted[offset : offset + limit]
    return {"items": [_serialize_doc(d) for d in page], "total": total}


@router.post("/documents/upload-text", status_code=status.HTTP_201_CREATED)
def upload_document_text(
    payload: DocumentTextUploadRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
    adapters: AdapterBundle = Depends(get_adapters),
    settings: Settings = Depends(get_settings),
):
    ensure_permission(ctx, "documents:write")
    safe_name = sanitize_filename(payload.filename)
    raw = payload.content.encode("utf-8")
    ok, err, _ = validate_upload_file(safe_name, len(raw), max_mb=settings.max_upload_mb)
    if not ok:
        raise HTTPException(status_code=400, detail=err)

    res = ingest_document_content(
        db=db,
        workspace_id=ctx.workspace.id,
        title=payload.title,
        filename=safe_name,
        raw_bytes=raw,
        embedding_adapter=adapters.embedding,
        collection_id=payload.collection_id,
        uploaded_by=ctx.user.id,
        source_authority=payload.source_authority,
        source_type=payload.source_type,
        jurisdiction=payload.jurisdiction,
        published_at=_parse_iso(payload.published_at),
        effective_at=_parse_iso(payload.effective_at),
        access_level=payload.access_level,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        is_synthetic=payload.is_synthetic,
    )

    monitoring_payload: dict[str, Any] | None = None
    if payload.run_monitoring and not res.is_duplicate_document:
        if payload.async_monitoring:
            job = enqueue_job(
                db=db,
                job_type="monitor_document",
                payload={"document_id": res.document.id, "budget_per_chunk": settings.reverse_budget_per_chunk},
                workspace_id=ctx.workspace.id,
                idempotency_key=f"mon:{res.document.id}:v{res.document.current_version}",
            )
            monitoring_payload = {"queued_job_id": job.id, "status": "queued"}
        else:
            mon = monitor_incoming_document(
                db=db,
                workspace_id=ctx.workspace.id,
                document=res.document,
                chunks=res.chunks,
                adapters=adapters,
                budget_per_chunk=settings.reverse_budget_per_chunk,
                non_hit_audit_rate=settings.non_hit_audit_rate,
                max_propagation_depth=settings.max_propagation_depth,
                max_alerts_per_doc=settings.alert_rate_limit_per_doc,
                actor_user_id=ctx.user.id,
            )
            monitoring_payload = {
                "chunks_processed": mon.chunks_processed,
                "candidates_retrieved": mon.candidates_retrieved,
                "verifications_run": mon.verifications_run,
                "impacts_created": mon.impacts_created,
                "alerts_created": mon.alerts_created,
                "verdicts": mon.verdicts_breakdown,
                "alert_ids": mon.alert_ids,
            }

    write_audit_log(
        db=db,
        action="document.uploaded",
        resource_type="document",
        resource_id=res.document.id,
        workspace_id=ctx.workspace.id,
        actor_user_id=ctx.user.id,
        details={"filename": safe_name, "chunks": len(res.chunks), "duplicate": res.is_duplicate_document},
    )
    return {
        "document": _serialize_doc(res.document),
        "chunks_created": len(res.chunks),
        "duplicate_chunks": res.duplicate_chunks,
        "is_duplicate_document": res.is_duplicate_document,
        "warnings": res.warnings,
        "injection_signals": res.injection_signals,
        "monitoring": monitoring_payload,
    }


@router.post("/documents/upload", status_code=status.HTTP_201_CREATED)
async def upload_document_file(
    file: UploadFile = File(...),
    title: str = Form(default=""),
    collection_id: str | None = Form(default=None),
    source_authority: float = Form(default=0.7),
    source_type: str = Form(default="policy"),
    jurisdiction: str | None = Form(default="global"),
    effective_at: str | None = Form(default=None),
    access_level: str = Form(default="workspace"),
    run_monitoring: bool = Form(default=True),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
    adapters: AdapterBundle = Depends(get_adapters),
    settings: Settings = Depends(get_settings),
):
    ensure_permission(ctx, "documents:write")
    safe_name = sanitize_filename(file.filename or "upload.txt")
    max_bytes = settings.max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    ok, err, _ = validate_upload_file(safe_name, len(data), max_mb=settings.max_upload_mb)
    if not ok:
        raise HTTPException(status_code=400, detail=err)

    res = ingest_document_content(
        db=db,
        workspace_id=ctx.workspace.id,
        title=title or safe_name,
        filename=safe_name,
        raw_bytes=data,
        embedding_adapter=adapters.embedding,
        collection_id=collection_id or None,
        uploaded_by=ctx.user.id,
        source_authority=source_authority,
        source_type=source_type,
        jurisdiction=jurisdiction,
        effective_at=_parse_iso(effective_at),
        access_level=access_level,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    safe_path = resolve_safe_storage_path(settings.upload_dir, ctx.workspace.id, res.document.id, safe_name)
    safe_path.write_bytes(data)
    res.document.storage_path = str(safe_path)

    monitoring_payload: dict[str, Any] | None = None
    if run_monitoring and not res.is_duplicate_document:
        mon = monitor_incoming_document(
            db=db,
            workspace_id=ctx.workspace.id,
            document=res.document,
            chunks=res.chunks,
            adapters=adapters,
            budget_per_chunk=settings.reverse_budget_per_chunk,
            non_hit_audit_rate=settings.non_hit_audit_rate,
            max_propagation_depth=settings.max_propagation_depth,
            max_alerts_per_doc=settings.alert_rate_limit_per_doc,
            actor_user_id=ctx.user.id,
        )
        monitoring_payload = {
            "chunks_processed": mon.chunks_processed,
            "candidates_retrieved": mon.candidates_retrieved,
            "verifications_run": mon.verifications_run,
            "alerts_created": mon.alerts_created,
            "verdicts": mon.verdicts_breakdown,
            "alert_ids": mon.alert_ids,
        }

    return {
        "document": _serialize_doc(res.document),
        "chunks_created": len(res.chunks),
        "is_duplicate_document": res.is_duplicate_document,
        "warnings": res.warnings,
        "injection_signals": res.injection_signals,
        "monitoring": monitoring_payload,
    }


@router.get("/documents/{document_id}")
def get_document_detail(
    document_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    doc = db.get(Document, document_id)
    if not doc or doc.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Document not found.")
    if not can_user_read_document(db, ctx.user, ctx.role, doc):
        raise HTTPException(status_code=403, detail="Access denied for this document.")

    versions = db.execute(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc.id)
        .order_by(DocumentVersion.version_number.desc())
    ).scalars().all()
    chunks = db.execute(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == doc.id, DocumentChunk.is_active.is_(True))
        .order_by(DocumentChunk.chunk_index.asc())
    ).scalars().all()
    return {
        "document": _serialize_doc(doc),
        "preview_text": versions[0].extracted_text if versions else "",
        "versions": [
            {
                "id": v.id,
                "version_number": v.version_number,
                "content_hash": v.content_hash,
                "char_count": v.char_count,
                "chunk_count": v.chunk_count,
                "change_summary": v.change_summary,
                "created_at": v.created_at.isoformat(),
            }
            for v in versions
        ],
        "chunks": [
            {
                "id": c.id,
                "chunk_index": c.chunk_index,
                "text": c.text,
                "char_start": c.char_start,
                "char_end": c.char_end,
                "is_duplicate": c.is_duplicate,
                "metadata": c.metadata_json or {},
            }
            for c in chunks
        ],
    }


@router.post("/documents/{document_id}/replace")
def replace_document(
    document_id: str,
    payload: DocumentTextUploadRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
    adapters: AdapterBundle = Depends(get_adapters),
    settings: Settings = Depends(get_settings),
):
    ensure_permission(ctx, "documents:write")
    doc = db.get(Document, document_id)
    if not doc or doc.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Document not found.")

    safe_name = sanitize_filename(payload.filename or doc.filename)
    raw = payload.content.encode("utf-8")
    ok, err, _ = validate_upload_file(safe_name, len(raw), max_mb=settings.max_upload_mb)
    if not ok:
        raise HTTPException(status_code=400, detail=err)

    try:
        res = ingest_document_content(
            db=db,
            workspace_id=ctx.workspace.id,
            title=payload.title or doc.title,
            filename=safe_name,
            raw_bytes=raw,
            embedding_adapter=adapters.embedding,
            uploaded_by=ctx.user.id,
            source_authority=payload.source_authority,
            jurisdiction=payload.jurisdiction,
            effective_at=_parse_iso(payload.effective_at),
            existing_document=doc,
            change_summary="Document replaced with new version",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    mon = None
    if payload.run_monitoring:
        m = monitor_incoming_document(
            db=db,
            workspace_id=ctx.workspace.id,
            document=res.document,
            chunks=res.chunks,
            adapters=adapters,
            budget_per_chunk=settings.reverse_budget_per_chunk,
            non_hit_audit_rate=settings.non_hit_audit_rate,
            max_propagation_depth=settings.max_propagation_depth,
            actor_user_id=ctx.user.id,
        )
        mon = {"alerts_created": m.alerts_created, "verifications_run": m.verifications_run, "verdicts": m.verdicts_breakdown}
    return {"document": _serialize_doc(res.document), "version": res.version.version_number, "monitoring": mon}


@router.post("/documents/{document_id}/permissions")
def set_document_permission(
    document_id: str,
    payload: PermissionGrantRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "documents:permissions")
    doc = db.get(Document, document_id)
    if not doc or doc.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Document not found.")
    existing = db.execute(
        select(DocumentPermission).where(
            DocumentPermission.document_id == doc.id,
            DocumentPermission.principal_type == payload.principal_type,
            DocumentPermission.principal_id == payload.principal_id,
        )
    ).scalar_one_or_none()
    if existing:
        existing.can_read = payload.can_read
        existing.can_write = payload.can_write
    else:
        db.add(
            DocumentPermission(
                workspace_id=ctx.workspace.id,
                document_id=doc.id,
                principal_type=payload.principal_type,
                principal_id=payload.principal_id,
                can_read=payload.can_read,
                can_write=payload.can_write,
            )
        )
    db.flush()
    return {"status": "updated"}


@router.post("/documents/{document_id}/archive")
def archive_document(
    document_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "documents:write")
    doc = db.get(Document, document_id)
    if not doc or doc.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Document not found.")
    doc.is_archived = True
    doc.status = "archived"
    write_audit_log(db=db, action="document.archived", resource_type="document", resource_id=doc.id, workspace_id=ctx.workspace.id, actor_user_id=ctx.user.id)
    return {"status": "archived"}


@router.delete("/documents/{document_id}")
def delete_document(
    document_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "documents:delete")
    doc = db.get(Document, document_id)
    if not doc or doc.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Document not found.")
    db.delete(doc)
    write_audit_log(db=db, action="document.deleted", resource_type="document", resource_id=document_id, workspace_id=ctx.workspace.id, actor_user_id=ctx.user.id)
    return {"status": "deleted"}
