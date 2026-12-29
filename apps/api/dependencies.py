"""FastAPI dependencies: DB sessions, authentication, RBAC, workspace isolation, and adapters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generator

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.config import Settings
from packages.core.adapters.factory import AdapterBundle
from packages.core.db import get_session_factory
from packages.core.ids import utc_now
from packages.core.models import ApiCredential, User, Workspace
from packages.security.passwords import hash_opaque_token
from packages.security.permissions import get_effective_workspace_role, has_permission, has_role_at_least
from packages.security.tokens import decode_access_token


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_adapters(request: Request) -> AdapterBundle:
    return request.app.state.adapters


def get_db(request: Request) -> Generator[Session, None, None]:
    settings: Settings = request.app.state.settings
    factory = get_session_factory(settings.database_url)
    db = factory()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token, settings.secret_key)
    if not payload or "sub" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token.")
    user = db.get(User, payload["sub"])
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account unavailable.")
    request.state.user_id = user.id
    return user


@dataclass
class WorkspaceContext:
    workspace: Workspace
    user: User
    role: str


def require_workspace_access(
    workspace_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> WorkspaceContext:
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")
    role = get_effective_workspace_role(db, user, workspace_id)
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you are not a member of this workspace.",
        )
    return WorkspaceContext(workspace=ws, user=user, role=role)


def ensure_permission(ctx: WorkspaceContext, permission: str) -> None:
    if not has_permission(ctx.role, permission):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied: requires '{permission}'.",
        )


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not has_role_at_least(user.global_role, "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator role required.")
    return user


@dataclass
class IntegrationContext:
    workspace_id: str
    credential: ApiCredential | None
    user: User | None
    role: str


def get_integration_context(
    workspace_id: str | None = None,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IntegrationContext:
    # Support API key authentication first
    if x_api_key:
        key_hash = hash_opaque_token(x_api_key.strip())
        cred = db.execute(
            select(ApiCredential).where(
                ApiCredential.key_hash == key_hash,
                ApiCredential.revoked_at.is_(None),
            )
        ).scalar_one_or_none()
        if cred is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked API key.")
        if workspace_id and workspace_id != cred.workspace_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API key not scoped to this workspace.")
        cred.last_used_at = utc_now()
        return IntegrationContext(workspace_id=cred.workspace_id, credential=cred, user=None, role="workspace_manager")

    # Otherwise accept Bearer JWT with explicit workspace_id
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        payload = decode_access_token(token, settings.secret_key)
        if not payload:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.")
        user = db.get(User, payload.get("sub", ""))
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User unavailable.")
        if not workspace_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="workspace_id is required with Bearer auth.")
        role = get_effective_workspace_role(db, user, workspace_id)
        if not role:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workspace access denied.")
        return IntegrationContext(workspace_id=workspace_id, credential=None, user=user, role=role)

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Provide X-API-Key or Bearer token.")
