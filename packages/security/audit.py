"""Audit logging helper with secret redaction."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from packages.core.logging_util import redact_value
from packages.core.models import AuditLog


def write_audit_log(
    db: Session,
    action: str,
    resource_type: str = "",
    resource_id: str | None = None,
    workspace_id: str | None = None,
    actor_user_id: str | None = None,
    actor_type: str = "user",
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        workspace_id=workspace_id,
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details_json=redact_value(None, details or {}),
        ip_address=ip_address,
    )
    db.add(entry)
    db.flush()
    return entry
