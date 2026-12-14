"""terminology_cache: reuse standardization outcomes, including misses

Every mapped or unmapped mention is stored with its mapping method, status and
triage reason, so a repeated mention is not re-queried and curation can review
why a term stayed unmapped. The unique key is
``(source_text, language, entity_type)``.

Revision ID: terminology_cache_20261212
Revises: clinical_events_20261212
Create Date: 2026-12-12
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "terminology_cache_20261212"
down_revision: Union[str, None] = "clinical_events_20261212"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the terminology cache table."""
    op.create_table(
        "terminology_cache",
        sa.Column(
            "cache_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False, server_default="pt"),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("ontology_id", sa.String(length=64), nullable=True),
        sa.Column("canonical_label", sa.Text(), nullable=True),
        sa.Column("mapping_method", sa.String(length=32), nullable=False),
        sa.Column("mapping_status", sa.String(length=32), nullable=False),
        sa.Column("unmapped_reason", sa.String(length=32), nullable=True),
        sa.Column("ontology_version", sa.String(length=32), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "source_text",
            "language",
            "entity_type",
            name="uq_terminology_cache_source",
        ),
    )
    op.create_index("ix_terminology_cache_status", "terminology_cache", ["mapping_status"])


def downgrade() -> None:
    """Drop the terminology cache table."""
    op.drop_index("ix_terminology_cache_status", table_name="terminology_cache")
    op.drop_table("terminology_cache")
