"""RBAC matrix and document-level access enforcement."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.enums import ROLE_HIERARCHY, AccessLevel, UserRole
from packages.core.models import Document, DocumentPermission, User, WorkspaceMembership

ROLE_PERMISSIONS: dict[str, list[str]] = {
    UserRole.VIEWER.value: [
        "documents:read",
        "rag:ask",
        "answers:read",
        "claims:read",
        "defeaters:read",
        "alerts:read",
        "research:read",
    ],
    UserRole.ANALYST.value: [
        "documents:read",
        "documents:write",
        "rag:ask",
        "answers:read",
        "answers:write",
        "claims:read",
        "defeaters:read",
        "defeaters:compile",
        "alerts:read",
        "alerts:triage",
        "revisions:propose",
        "research:read",
        "research:run",
    ],
    UserRole.WORKSPACE_MANAGER.value: [
        "documents:read",
        "documents:write",
        "documents:delete",
        "documents:permissions",
        "rag:ask",
        "answers:read",
        "answers:write",
        "claims:read",
        "defeaters:read",
        "defeaters:compile",
        "alerts:read",
        "alerts:triage",
        "revisions:propose",
        "revisions:approve",
        "research:read",
        "research:run",
        "workspaces:manage",
        "integrations:manage",
        "audit:read",
    ],
    UserRole.ADMIN.value: [
        "*",
    ],
}


def has_role_at_least(user_role: str, required_role: str) -> bool:
    return ROLE_HIERARCHY.get(user_role, 0) >= ROLE_HIERARCHY.get(required_role, 999)


def has_permission(user_role: str, permission: str) -> bool:
    perms = ROLE_PERMISSIONS.get(user_role, [])
    return "*" in perms or permission in perms


def get_effective_workspace_role(db: Session, user: User, workspace_id: str) -> str | None:
    if user.global_role == UserRole.ADMIN.value:
        return UserRole.ADMIN.value
    membership = db.execute(
        select(WorkspaceMembership).where(
            WorkspaceMembership.workspace_id == workspace_id,
            WorkspaceMembership.user_id == user.id,
        )
    ).scalar_one_or_none()
    return membership.role if membership else None


def can_user_read_document(db: Session, user: User | None, user_role: str, doc: Document) -> bool:
    """Enforce document-level access control BEFORE retrieval, matching, and alerting."""
    if user_role == UserRole.ADMIN.value:
        return True
    if doc.access_level in (AccessLevel.PUBLIC.value, AccessLevel.WORKSPACE.value):
        return True
    # Restricted or confidential documents require explicit grant or manager role
    if doc.access_level == AccessLevel.RESTRICTED.value and has_role_at_least(
        user_role, UserRole.WORKSPACE_MANAGER.value
    ):
        return True
    if user is None:
        return False
    if doc.uploaded_by == user.id:
        return True

    perms = db.execute(
        select(DocumentPermission).where(
            DocumentPermission.document_id == doc.id,
            DocumentPermission.can_read.is_(True),
        )
    ).scalars().all()
    for p in perms:
        if p.principal_type == "user" and p.principal_id == user.id:
            return True
        if p.principal_type == "role" and has_role_at_least(user_role, p.principal_id):
            return True
    return False
