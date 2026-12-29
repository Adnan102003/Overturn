"""ID and timestamp helpers."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone


def new_id() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def generate_api_key(prefix: str = "ovt") -> str:
    return f"{prefix}_{secrets.token_urlsafe(32)}"


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)
