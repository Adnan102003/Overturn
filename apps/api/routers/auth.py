"""Authentication, registration, refresh-token rotation, profile, and password management."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.config import Settings
from apps.api.dependencies import get_current_user, get_db, get_settings
from apps.api.services.bootstrap import ensure_default_workspace_for_user
from packages.core.enums import UserRole
from packages.core.ids import generate_token, utc_now
from packages.core.models import User, UserSession, WorkspaceMembership
from packages.security.audit import write_audit_log
from packages.security.passwords import (
    hash_opaque_token,
    hash_password,
    validate_password_strength,
    verify_password,
)
from packages.security.tokens import create_access_token

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = None
    preferences: dict[str, Any] | None = None


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


def _issue_session_tokens(db: Session, user: User, settings: Settings, request: Request) -> dict[str, Any]:
    access_token = create_access_token(
        subject=user.id,
        secret_key=settings.secret_key,
        expires_minutes=settings.access_token_minutes,
        extra_claims={"role": user.global_role, "email": user.email},
    )
    refresh_raw = generate_token(36)
    sess = UserSession(
        user_id=user.id,
        refresh_token_hash=hash_opaque_token(refresh_raw),
        expires_at=utc_now() + timedelta(days=settings.refresh_token_days),
        user_agent=(request.headers.get("user-agent") or "")[:250],
        ip_address=request.client.host if request.client else None,
    )
    db.add(sess)
    db.flush()
    return {
        "access_token": access_token,
        "refresh_token": refresh_raw,
        "token_type": "bearer",
        "expires_in_seconds": settings.access_token_minutes * 60,
    }


def _serialize_user(db: Session, user: User) -> dict[str, Any]:
    mems = db.execute(select(WorkspaceMembership).where(WorkspaceMembership.user_id == user.id)).scalars().all()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "global_role": user.global_role,
        "is_active": user.is_active,
        "preferences": user.preferences_json or {},
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "workspaces": [{"workspace_id": m.workspace_id, "role": m.role} for m in mems],
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please provide a valid email address.")
    ok, msg = validate_password_strength(payload.password)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)

    exists = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    # Never silently grant admin to random registrations; first user stays workspace_manager unless created via admin CLI
    user_count = db.execute(select(func.count(User.id))).scalar_one()
    role = UserRole.ANALYST.value if user_count > 0 else UserRole.WORKSPACE_MANAGER.value

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        global_role=role,
        is_active=True,
        last_login_at=utc_now(),
    )
    db.add(user)
    db.flush()
    ws = ensure_default_workspace_for_user(db, user)
    tokens = _issue_session_tokens(db, user, settings, request)
    write_audit_log(
        db=db,
        action="auth.register",
        resource_type="user",
        resource_id=user.id,
        workspace_id=ws.id,
        actor_user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    return {**tokens, "user": _serialize_user(db, user), "default_workspace_id": ws.id}


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    email = payload.email.strip().lower()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        write_audit_log(
            db=db,
            action="auth.login_failed",
            resource_type="user",
            details={"email": email},
            ip_address=request.client.host if request.client else None,
        )
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")

    user.last_login_at = utc_now()
    ws = ensure_default_workspace_for_user(db, user)
    tokens = _issue_session_tokens(db, user, settings, request)
    write_audit_log(
        db=db,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        workspace_id=ws.id,
        actor_user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    return {**tokens, "user": _serialize_user(db, user), "default_workspace_id": ws.id}


@router.post("/refresh")
def refresh_token(
    payload: RefreshRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    rhash = hash_opaque_token(payload.refresh_token.strip())
    sess = db.execute(select(UserSession).where(UserSession.refresh_token_hash == rhash)).scalar_one_or_none()
    if sess is None or sess.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token.")
    from datetime import timezone
    exp = sess.expires_at if sess.expires_at.tzinfo else sess.expires_at.replace(tzinfo=timezone.utc)
    if exp < utc_now():
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token.")

    user = db.get(User, sess.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User account unavailable.")

    # Rotate refresh token
    sess.revoked_at = utc_now()
    tokens = _issue_session_tokens(db, user, settings, request)
    return {**tokens, "user": _serialize_user(db, user)}


@router.post("/logout")
def logout(
    payload: RefreshRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload and payload.refresh_token:
        rhash = hash_opaque_token(payload.refresh_token.strip())
        sess = db.execute(
            select(UserSession).where(UserSession.refresh_token_hash == rhash, UserSession.user_id == user.id)
        ).scalar_one_or_none()
        if sess:
            sess.revoked_at = utc_now()
    write_audit_log(db=db, action="auth.logout", resource_type="user", resource_id=user.id, actor_user_id=user.id)
    return {"status": "logged_out"}


@router.get("/me")
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _serialize_user(db, user)


@router.patch("/me")
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()[:160]
    if payload.preferences is not None:
        user.preferences_json = {**(user.preferences_json or {}), **payload.preferences}
    db.flush()
    return _serialize_user(db, user)


@router.post("/change-password")
def change_password(
    payload: PasswordChangeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    ok, msg = validate_password_strength(payload.new_password)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    user.password_hash = hash_password(payload.new_password)
    # Revoke active refresh sessions on password change
    sessions = db.execute(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
    ).scalars().all()
    for s in sessions:
        s.revoked_at = utc_now()
    write_audit_log(db=db, action="auth.password_changed", resource_type="user", resource_id=user.id, actor_user_id=user.id)
    return {"status": "password_updated"}
