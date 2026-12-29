"""Alert inbox, permission-safe filtering, human verdicts, and notifications."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.dependencies import WorkspaceContext, ensure_permission, get_db, require_workspace_access
from packages.core.enums import AlertStatus
from packages.core.ids import utc_now
from packages.core.models import Alert, Document, Notification, UserVerdict
from packages.security.audit import write_audit_log
from packages.security.permissions import can_user_read_document

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}", tags=["Alerts & Notifications"])


class VerdictSubmitRequest(BaseModel):
    verdict: str
    is_false_positive: bool = False
    comment: str = ""


def _serialize_alert(al: Alert, doc_title: str = "") -> dict:
    return {
        "id": al.id,
        "workspace_id": al.workspace_id,
        "answer_id": al.answer_id,
        "claim_id": al.claim_id,
        "defeater_id": al.defeater_id,
        "document_id": al.document_id,
        "document_title": doc_title,
        "chunk_id": al.chunk_id,
        "title": al.title,
        "verdict": al.verdict,
        "severity": al.severity,
        "status": al.status,
        "confidence": al.confidence,
        "explanation": al.explanation,
        "old_claim_text": al.old_claim_text,
        "new_evidence_text": al.new_evidence_text,
        "original_answer_text": al.original_answer_text,
        "proposed_revision_text": al.proposed_revision_text,
        "trace": al.trace_json or {},
        "created_at": al.created_at.isoformat(),
    }


@router.get("/alerts")
def list_alerts(
    status_filter: str | None = Query(default=None, alias="status"),
    verdict: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    search: str | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    stmt = select(Alert).where(Alert.workspace_id == ctx.workspace.id)
    if status_filter:
        stmt = stmt.where(Alert.status == status_filter.lower())
    if verdict:
        stmt = stmt.where(Alert.verdict == verdict.upper())
    if severity:
        stmt = stmt.where(Alert.severity == severity.lower())
    alerts = db.execute(stmt.order_by(Alert.created_at.desc())).scalars().all()

    # CRITICAL SECURITY CHECK: Never expose an alert revealing a document the user cannot read!
    visible = []
    for al in alerts:
        doc = db.get(Document, al.document_id)
        if doc is None:
            continue
        if not can_user_read_document(db, ctx.user, ctx.role, doc):
            continue
        if search:
            s = search.lower()
            if s not in al.title.lower() and s not in al.old_claim_text.lower() and s not in al.new_evidence_text.lower():
                continue
        visible.append(_serialize_alert(al, doc.title))

    unread_count = sum(1 for a in visible if a["status"] == AlertStatus.UNREAD.value)
    return {"items": visible, "unread_count": unread_count, "total": len(visible)}


@router.get("/alerts/{alert_id}")
def get_alert_detail(
    alert_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    al = db.get(Alert, alert_id)
    if not al or al.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Alert not found.")
    doc = db.get(Document, al.document_id)
    if not doc or not can_user_read_document(db, ctx.user, ctx.role, doc):
        raise HTTPException(status_code=403, detail="Access denied: underlying source document is restricted.")
    verdicts = db.execute(
        select(UserVerdict).where(UserVerdict.alert_id == al.id).order_by(UserVerdict.created_at.desc())
    ).scalars().all()
    return {
        "alert": _serialize_alert(al, doc.title),
        "human_verdicts": [
            {
                "id": v.id,
                "user_id": v.user_id,
                "verdict": v.verdict,
                "is_false_positive": v.is_false_positive,
                "comment": v.comment,
                "created_at": v.created_at.isoformat(),
            }
            for v in verdicts
        ],
    }


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "alerts:triage")
    al = db.get(Alert, alert_id)
    if not al or al.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Alert not found.")
    doc = db.get(Document, al.document_id)
    if not doc or not can_user_read_document(db, ctx.user, ctx.role, doc):
        raise HTTPException(status_code=403, detail="Access denied.")
    al.status = AlertStatus.ACKNOWLEDGED.value
    al.acknowledged_by = ctx.user.id
    al.acknowledged_at = utc_now()
    write_audit_log(db=db, action="alert.acknowledged", resource_type="alert", resource_id=al.id, workspace_id=ctx.workspace.id, actor_user_id=ctx.user.id)
    return {"id": al.id, "status": al.status}


@router.post("/alerts/{alert_id}/dismiss")
def dismiss_alert(
    alert_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "alerts:triage")
    al = db.get(Alert, alert_id)
    if not al or al.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Alert not found.")
    doc = db.get(Document, al.document_id)
    if not doc or not can_user_read_document(db, ctx.user, ctx.role, doc):
        raise HTTPException(status_code=403, detail="Access denied.")
    al.status = AlertStatus.DISMISSED.value
    write_audit_log(db=db, action="alert.dismissed", resource_type="alert", resource_id=al.id, workspace_id=ctx.workspace.id, actor_user_id=ctx.user.id)
    return {"id": al.id, "status": al.status}


@router.post("/alerts/{alert_id}/verdict")
def submit_human_verdict(
    alert_id: str,
    payload: VerdictSubmitRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "alerts:triage")
    al = db.get(Alert, alert_id)
    if not al or al.workspace_id != ctx.workspace.id:
        raise HTTPException(status_code=404, detail="Alert not found.")
    doc = db.get(Document, al.document_id)
    if not doc or not can_user_read_document(db, ctx.user, ctx.role, doc):
        raise HTTPException(status_code=403, detail="Access denied.")
    uv = UserVerdict(
        workspace_id=ctx.workspace.id,
        alert_id=al.id,
        user_id=ctx.user.id,
        verdict=payload.verdict.upper(),
        is_false_positive=payload.is_false_positive,
        comment=payload.comment,
    )
    db.add(uv)
    if payload.is_false_positive:
        al.status = AlertStatus.DISMISSED.value
    else:
        al.status = AlertStatus.RESOLVED.value
    write_audit_log(
        db=db,
        action="alert.verdict_submitted",
        resource_type="alert",
        resource_id=al.id,
        workspace_id=ctx.workspace.id,
        actor_user_id=ctx.user.id,
        details={"verdict": uv.verdict, "is_false_positive": uv.is_false_positive},
    )
    return {"id": uv.id, "alert_status": al.status, "verdict": uv.verdict, "is_false_positive": uv.is_false_positive}


@router.get("/notifications")
def list_notifications(ctx: WorkspaceContext = Depends(require_workspace_access), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Notification)
        .where(Notification.workspace_id == ctx.workspace.id, Notification.user_id == ctx.user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
    ).scalars().all()
    return {
        "items": [
            {
                "id": n.id,
                "alert_id": n.alert_id,
                "title": n.title,
                "message": n.message,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in rows
        ],
        "unread_count": sum(1 for n in rows if not n.is_read),
    }


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    n = db.get(Notification, notification_id)
    if not n or n.workspace_id != ctx.workspace.id or n.user_id != ctx.user.id:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    return {"id": n.id, "is_read": True}
