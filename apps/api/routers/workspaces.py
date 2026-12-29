"""Workspace creation, membership management, and isolation."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.dependencies import (
    WorkspaceContext,
    ensure_permission,
    get_current_user,
    get_db,
    require_workspace_access,
)
from packages.core.enums import UserRole
from packages.core.ids import new_id
from packages.core.models import Alert, Answer, Document, User, Workspace, WorkspaceMembership
from packages.security.audit import write_audit_log
from packages.security.permissions import can_user_read_document

router = APIRouter(prefix="/api/v1/workspaces", tags=["Workspaces"])


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""


class WorkspaceUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    settings: dict[str, Any] | None = None


class MemberAddRequest(BaseModel):
    email: str
    role: str = Field(default=UserRole.ANALYST.value)


class MemberRoleUpdateRequest(BaseModel):
    role: str


@router.get("")
def list_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.global_role == UserRole.ADMIN.value:
        workspaces = db.execute(select(Workspace).order_by(Workspace.created_at.desc())).scalars().all()
        role_map = {ws.id: UserRole.ADMIN.value for ws in workspaces}
    else:
        mems = db.execute(select(WorkspaceMembership).where(WorkspaceMembership.user_id == user.id)).scalars().all()
        role_map = {m.workspace_id: m.role for m in mems}
        workspaces = (
            db.execute(select(Workspace).where(Workspace.id.in_(list(role_map.keys())))).scalars().all()
            if role_map
            else []
        )

    out = []
    for ws in workspaces:
        doc_count = db.execute(select(func.count(Document.id)).where(Document.workspace_id == ws.id, Document.is_archived.is_(False))).scalar_one()
        ans_count = db.execute(select(func.count(Answer.id)).where(Answer.workspace_id == ws.id)).scalar_one()
        role = role_map.get(ws.id, "viewer")
        unread_rows = db.execute(select(Alert).where(Alert.workspace_id == ws.id, Alert.status == "unread")).scalars().all()
        unread_alerts = 0
        for al in unread_rows:
            doc = db.get(Document, al.document_id)
            if doc is not None and can_user_read_document(db, user, role, doc):
                unread_alerts += 1
        out.append(
            {
                "id": ws.id,
                "name": ws.name,
                "slug": ws.slug,
                "description": ws.description,
                "role": role,
                "settings": ws.settings_json or {},
                "stats": {
                    "documents": doc_count,
                    "answers": ans_count,
                    "unread_alerts": unread_alerts,
                },
                "created_at": ws.created_at.isoformat(),
            }
        )
    return {"items": out}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base_slug = re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-")[:80] or "workspace"
    slug = f"{base_slug}-{new_id()[:6]}"
    ws = Workspace(
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip(),
        created_by=user.id,
    )
    db.add(ws)
    db.flush()
    db.add(
        WorkspaceMembership(
            workspace_id=ws.id,
            user_id=user.id,
            role=UserRole.ADMIN.value if user.global_role == UserRole.ADMIN.value else UserRole.WORKSPACE_MANAGER.value,
        )
    )
    write_audit_log(db=db, action="workspace.created", resource_type="workspace", resource_id=ws.id, workspace_id=ws.id, actor_user_id=user.id)
    return {"id": ws.id, "name": ws.name, "slug": ws.slug, "description": ws.description}


@router.get("/{workspace_id}")
def get_workspace(ctx: WorkspaceContext = Depends(require_workspace_access)):
    ws = ctx.workspace
    return {
        "id": ws.id,
        "name": ws.name,
        "slug": ws.slug,
        "description": ws.description,
        "role": ctx.role,
        "settings": ws.settings_json or {},
        "created_at": ws.created_at.isoformat(),
    }


@router.patch("/{workspace_id}")
def update_workspace(
    payload: WorkspaceUpdateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "workspaces:manage")
    if payload.name is not None:
        ctx.workspace.name = payload.name.strip()
    if payload.description is not None:
        ctx.workspace.description = payload.description.strip()
    if payload.settings is not None:
        ctx.workspace.settings_json = {**(ctx.workspace.settings_json or {}), **payload.settings}
    db.flush()
    return {"id": ctx.workspace.id, "name": ctx.workspace.name, "settings": ctx.workspace.settings_json}


@router.get("/{workspace_id}/members")
def list_members(ctx: WorkspaceContext = Depends(require_workspace_access), db: Session = Depends(get_db)):
    mems = db.execute(
        select(WorkspaceMembership).where(WorkspaceMembership.workspace_id == ctx.workspace.id)
    ).scalars().all()
    out = []
    for m in mems:
        u = db.get(User, m.user_id)
        if u:
            out.append({"id": m.id, "user_id": u.id, "email": u.email, "full_name": u.full_name, "role": m.role})
    return {"items": out}


@router.post("/{workspace_id}/members", status_code=status.HTTP_201_CREATED)
def add_member(
    payload: MemberAddRequest,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "workspaces:manage")
    valid_roles = {r.value for r in UserRole}
    if payload.role not in valid_roles:
        raise HTTPException(status_code=400, detail=f"Invalid role. Allowed: {sorted(valid_roles)}")
    target = db.execute(select(User).where(User.email == payload.email.strip().lower())).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=404, detail="No user found with that email.")
    existing = db.execute(
        select(WorkspaceMembership).where(
            WorkspaceMembership.workspace_id == ctx.workspace.id,
            WorkspaceMembership.user_id == target.id,
        )
    ).scalar_one_or_none()
    if existing:
        existing.role = payload.role
        mem = existing
    else:
        mem = WorkspaceMembership(workspace_id=ctx.workspace.id, user_id=target.id, role=payload.role)
        db.add(mem)
    db.flush()
    write_audit_log(
        db=db,
        action="workspace.member_updated",
        resource_type="workspace_membership",
        resource_id=mem.id,
        workspace_id=ctx.workspace.id,
        actor_user_id=ctx.user.id,
        details={"target_user_id": target.id, "role": payload.role},
    )
    return {"id": mem.id, "user_id": target.id, "email": target.email, "role": mem.role}


@router.delete("/{workspace_id}/members/{member_user_id}")
def remove_member(
    member_user_id: str,
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: Session = Depends(get_db),
):
    ensure_permission(ctx, "workspaces:manage")
    mem = db.execute(
        select(WorkspaceMembership).where(
            WorkspaceMembership.workspace_id == ctx.workspace.id,
            WorkspaceMembership.user_id == member_user_id,
        )
    ).scalar_one_or_none()
    if not mem:
        raise HTTPException(status_code=404, detail="Membership not found.")
    db.delete(mem)
    return {"status": "removed"}
