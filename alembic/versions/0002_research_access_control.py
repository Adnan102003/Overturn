"""Add workspace ownership & visibility columns to research tables.

Revision ID: 0002_research_access_control
Revises: 0001_initial_schema
Create Date: 2026-12-30
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision: str = "0002_research_access_control"
down_revision: str | None = "0001_initial_schema"
branch_labels = None
depends_on = None


def _existing_cols(bind, table: str) -> set[str]:
    insp = sa.inspect(bind)
    return {c["name"] for c in insp.get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    for table, default_vis in (("benchmark_datasets", "public"), ("experiments", "workspace")):
        cols = _existing_cols(bind, table)
        if "workspace_id" not in cols:
            op.add_column(table, sa.Column("workspace_id", sa.String(36), nullable=True))
        if "created_by" not in cols:
            op.add_column(table, sa.Column("created_by", sa.String(36), nullable=True))
        if "visibility" not in cols:
            op.add_column(table, sa.Column("visibility", sa.String(24), nullable=False, server_default=default_vis))


def downgrade() -> None:
    for table in ("experiments", "benchmark_datasets"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column("visibility")
            batch_op.drop_column("created_by")
            batch_op.drop_column("workspace_id")
