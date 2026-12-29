"""Initial Overturn schema (all 38 tables).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-28
"""
from __future__ import annotations

from alembic import op

from packages.core.db import Base
from packages.core import models  # noqa: F401

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
