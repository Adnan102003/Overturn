"""Administration, health, background job monitoring, model config, audit logs, and demo seeding."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from apps.api.config import Settings
from apps.api.dependencies import (
    WorkspaceContext,
    get_adapters,
    get_db,
    get_settings,
    require_admin,
    require_workspace_access,
)
from apps.api.services.bootstrap import run_synthetic_demo_into_workspace
from apps.api.services.worker import execute_job, process_pending_jobs
from packages.core.adapters.factory import AdapterBundle
from packages.core.adapters.lazy import detect_onnx_support, global_model_slot
from packages.core.adapters.onnx_neural import detect_local_onnx_models
from packages.core.capabilities import detect_capabilities
from packages.core.memory import get_process_memory_mb
from packages.core.enums import JobStatus, UserRole
from packages.core.models import (
    Alert,
    Answer,
    AuditLog,
    BackgroundJob,
    Claim,
    Defeater,
    Document,
    ModelConfiguration,
    SystemSetting,
    User,
    Workspace,
)
from packages.monitoring.telemetry import metrics
from packages.security.audit import write_audit_log

router = APIRouter(tags=["Administration & System"])


class SettingUpdateRequest(BaseModel):
    value: dict[str, Any]
    description: str = ""


class UserRoleUpdateRequest(BaseModel):
    global_role: str
    is_active: bool = True


@router.get("/api/v1/health")
def health(settings: Settings = Depends(get_settings), adapters: AdapterBundle = Depends(get_adapters)):
    return {
        "status": "ok",
        "app": settings.app_name,
        "operating_mode": adapters.operating_mode,
        "database_backend": "sqlite" if settings.database_url.startswith("sqlite") else "postgresql",
        "llm_provider": adapters.llm.metadata.provider,
        "llm_model": adapters.llm.metadata.model_name,
        "embedding_model": adapters.embedding.metadata.model_name,
        "nli_model": adapters.nli.metadata.model_name,
        "inference_capabilities": {
            "deterministic_inference": True,
            "neural_semantic_verification": bool(adapters.neural_nli_available or adapters.neural_embedding_available),
            "neural_nli_active": adapters.neural_nli_available,
            "neural_embedding_active": adapters.neural_embedding_available,
            "generative_llm_inference": adapters.llm.metadata.is_real_ai,
        },
        "is_real_ai": adapters.llm.metadata.is_real_ai,
        "fallback_reason": adapters.fallback_reason,
        "process_memory": get_process_memory_mb(),
    }


@router.get("/api/v1/system/capabilities")
def system_capabilities(settings: Settings = Depends(get_settings)):
    """Memory-aware hardware, OS RSS, ONNX, and local model capability probe."""
    caps = detect_capabilities(settings.ollama_base_url).to_dict()
    caps["process_memory"] = get_process_memory_mb()
    caps["onnx"] = detect_onnx_support()
    caps["onnx_models"] = detect_local_onnx_models()
    caps["lazy_model_slot"] = global_model_slot.stats()
    return caps


@router.get("/api/v1/ready")
def readiness(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ready", "database": "connected"}


@router.get("/api/v1/workspaces/{workspace_id}/overview")
def workspace_overview(
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
    adapters: AdapterBundle = Depends(get_adapters),
):
    wid = ctx.workspace.id
    docs = db.execute(select(func.count(Document.id)).where(Document.workspace_id == wid, Document.is_archived.is_(False))).scalar_one()
    answers = db.execute(select(func.count(Answer.id)).where(Answer.workspace_id == wid)).scalar_one()
    watched = db.execute(select(func.count(Answer.id)).where(Answer.workspace_id == wid, Answer.is_watched.is_(True))).scalar_one()
    claims = db.execute(select(func.count(Claim.id)).where(Claim.workspace_id == wid)).scalar_one()
    defeaters = db.execute(select(func.count(Defeater.id)).where(Defeater.workspace_id == wid)).scalar_one()
    alerts_total = db.execute(select(func.count(Alert.id)).where(Alert.workspace_id == wid)).scalar_one()
    alerts_unread = db.execute(select(func.count(Alert.id)).where(Alert.workspace_id == wid, Alert.status == "unread")).scalar_one()
    jobs_queued = db.execute(select(func.count(BackgroundJob.id)).where(BackgroundJob.status.in_(["queued", "failed"]))).scalar_one()

    state_rows = db.execute(
        select(Claim.state, func.count(Claim.id)).where(Claim.workspace_id == wid).group_by(Claim.state)
    ).all()
    verdict_rows = db.execute(
        select(Alert.verdict, func.count(Alert.id)).where(Alert.workspace_id == wid).group_by(Alert.verdict)
    ).all()
    recent_alerts = db.execute(
        select(Alert).where(Alert.workspace_id == wid).order_by(Alert.created_at.desc()).limit(5)
    ).scalars().all()

    return {
        "workspace": {"id": wid, "name": ctx.workspace.name, "role": ctx.role},
        "operating_mode": adapters.operating_mode,
        "is_real_ai": adapters.llm.metadata.is_real_ai,
        "llm_model": adapters.llm.metadata.model_name,
        "embedding_model": adapters.embedding.metadata.model_name,
        "metrics": {
            "documents": docs,
            "answers": answers,
            "watched_answers": watched,
            "claims": claims,
            "defeaters": defeaters,
            "alerts_total": alerts_total,
            "alerts_unread": alerts_unread,
            "jobs_pending": jobs_queued,
        },
        "claims_by_state": {k: v for k, v in state_rows},
        "alerts_by_verdict": {k: v for k, v in verdict_rows},
        "recent_alerts": [
            {
                "id": a.id,
                "title": a.title,
                "verdict": a.verdict,
                "severity": a.severity,
                "status": a.status,
                "confidence": a.confidence,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_alerts
        ],
    }


@router.post("/api/v1/workspaces/{workspace_id}/demo/seed")
def seed_demo(
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
    adapters: AdapterBundle = Depends(get_adapters),
):
    return run_synthetic_demo_into_workspace(db, ctx.workspace, ctx.user, adapters)


# ---- Admin-only Operations ----

@router.get("/api/v1/admin/users")
def admin_list_users(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = db.execute(select(User).order_by(User.created_at.desc())).scalars().all()
    return {
        "items": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "global_role": u.global_role,
                "is_active": u.is_active,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                "created_at": u.created_at.isoformat(),
            }
            for u in users
        ]
    }


@router.patch("/api/v1/admin/users/{user_id}")
def admin_update_user(
    user_id: str,
    payload: UserRoleUpdateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.global_role not in {r.value for r in UserRole}:
        raise HTTPException(status_code=400, detail="Invalid role.")
    target.global_role = payload.global_role
    target.is_active = payload.is_active
    write_audit_log(db=db, action="admin.user_updated", resource_type="user", resource_id=target.id, actor_user_id=admin.id, details=payload.model_dump())
    return {"id": target.id, "global_role": target.global_role, "is_active": target.is_active}


@router.get("/api/v1/admin/jobs")
def admin_list_jobs(
    status_filter: str | None = Query(default=None, alias="status"),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(BackgroundJob).order_by(BackgroundJob.created_at.desc()).limit(200)
    if status_filter:
        stmt = stmt.where(BackgroundJob.status == status_filter.lower())
    jobs = db.execute(stmt).scalars().all()
    return {
        "items": [
            {
                "id": j.id,
                "workspace_id": j.workspace_id,
                "job_type": j.job_type,
                "status": j.status,
                "attempts": j.attempts,
                "max_attempts": j.max_attempts,
                "error_message": j.error_message,
                "result": j.result_json or {},
                "created_at": j.created_at.isoformat(),
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
            }
            for j in jobs
        ]
    }


@router.post("/api/v1/admin/jobs/process")
def admin_process_jobs(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    adapters: AdapterBundle = Depends(get_adapters),
):
    return process_pending_jobs(db, adapters)


@router.post("/api/v1/admin/jobs/{job_id}/retry")
def admin_retry_job(
    job_id: str,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    adapters: AdapterBundle = Depends(get_adapters),
):
    job = db.get(BackgroundJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    job.status = JobStatus.QUEUED.value
    job.attempts = 0
    executed = execute_job(db, job, adapters)
    return {"id": executed.id, "status": executed.status, "result": executed.result_json}


@router.get("/api/v1/admin/audit-logs")
def admin_audit_logs(
    limit: int = Query(default=150, ge=1, le=500),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).scalars().all()
    return {
        "items": [
            {
                "id": r.id,
                "workspace_id": r.workspace_id,
                "actor_user_id": r.actor_user_id,
                "actor_type": r.actor_type,
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "details": r.details_json or {},
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/api/v1/admin/settings")
def admin_get_settings(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(SystemSetting)).scalars().all()
    models = db.execute(select(ModelConfiguration)).scalars().all()
    return {
        "settings": {r.key: {"value": r.value_json, "description": r.description} for r in rows},
        "models": [
            {
                "id": m.id,
                "name": m.name,
                "operating_mode": m.operating_mode,
                "llm_provider": m.llm_provider,
                "llm_model": m.llm_model,
                "embedding_provider": m.embedding_provider,
                "embedding_model": m.embedding_model,
                "is_active": m.is_active,
            }
            for m in models
        ],
        "telemetry": metrics.snapshot(),
    }


@router.put("/api/v1/admin/settings/{key}")
def admin_update_setting(
    key: str,
    payload: SettingUpdateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    s = db.get(SystemSetting, key)
    if s is None:
        s = SystemSetting(key=key, value_json=payload.value, description=payload.description)
        db.add(s)
    else:
        s.value_json = payload.value
        if payload.description:
            s.description = payload.description
    write_audit_log(db=db, action="admin.setting_updated", resource_type="system_setting", resource_id=key, actor_user_id=admin.id)
    return {"key": key, "value": s.value_json}


@router.get("/api/v1/admin/stats")
def admin_stats(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {
        "users": db.execute(select(func.count(User.id))).scalar_one(),
        "workspaces": db.execute(select(func.count(Workspace.id))).scalar_one(),
        "documents": db.execute(select(func.count(Document.id))).scalar_one(),
        "answers": db.execute(select(func.count(Answer.id))).scalar_one(),
        "claims": db.execute(select(func.count(Claim.id))).scalar_one(),
        "defeaters": db.execute(select(func.count(Defeater.id))).scalar_one(),
        "alerts": db.execute(select(func.count(Alert.id))).scalar_one(),
        "jobs_total": db.execute(select(func.count(BackgroundJob.id))).scalar_one(),
        "telemetry": metrics.snapshot(),
    }
