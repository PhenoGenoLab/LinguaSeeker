"""source_conflicts: intra-document disagreements awaiting review

A conflict is a claim, not a verdict: it stores both sides (fact id, value, quote,
span, polarity, scope) and stays ``unresolved`` until a reviewer records who
resolved it. Downstream evidence promotion must treat unresolved conflicts as
open questions.

Revision ID: source_conflicts_20261212
Revises: terminology_cache_20261212
Create Date: 2026-12-12
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "source_conflicts_20261212"
down_revision: Union[str, None] = "terminology_cache_20261212"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the source conflict table."""
    op.create_table(
        "source_conflicts",
        sa.Column("conflict_id", sa.String(length=32), primary_key=True),
        sa.Column("document_id", sa.String(length=128), nullable=False),
        sa.Column("conflict_type", sa.String(length=32), nullable=False),
        sa.Column(
            "claims",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="unresolved"),
        sa.Column("resolved_by", sa.String(length=128), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pipeline_version", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_source_conflicts_document_status",
        "source_conflicts",
        ["document_id", "status"],
    )


def downgrade() -> None:
    """Drop the source conflict table."""
    op.drop_index("ix_source_conflicts_document_status", table_name="source_conflicts")
    op.drop_table("source_conflicts")
