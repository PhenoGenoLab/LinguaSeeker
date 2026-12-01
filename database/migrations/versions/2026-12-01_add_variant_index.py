"""variant index read model

Materializes the per-variant aggregation keyed by owner. Each row keeps a
per-source contribution map so standardization and review refresh only the
affected document instead of rebuilding the whole corpus.

Revision ID: variant_index_20261201
Revises: graph_tables_20261130
Create Date: 2026-12-01
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "variant_index_20261201"
down_revision: Union[str, None] = "graph_tables_20261130"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the per-variant read model and its filter indexes."""
    op.create_table(
        "variant_index_entries",
        sa.Column(
            "variant_index_entry_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
        ),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("variant_slug", sa.Text(), nullable=False),
        sa.Column("gene", sa.Text(), nullable=False, server_default=""),
        sa.Column("variant", sa.Text(), nullable=False, server_default=""),
        sa.Column("disease", sa.Text(), nullable=False, server_default=""),
        sa.Column("classification", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "classification_level",
            sa.String(length=32),
            nullable=False,
            server_default="uncertain",
        ),
        sa.Column("evidence_group_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("literature_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("avg_confidence", sa.Numeric(precision=6, scale=5), nullable=False, server_default=sa.text("0")),
        sa.Column("field_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "category_distribution",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "review_status",
            sa.String(length=32),
            nullable=False,
            server_default="provisional",
        ),
        sa.Column(
            "review_progress",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("evidence_created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("group_ids", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column(
            "source_document_ids",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "source_languages",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "group_document_pairs",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("representative", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("sources", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "owner_user_id",
            "variant_slug",
            name="uq_variant_index_entries_owner_slug",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(
        "ix_variant_index_entries_owner_updated",
        "variant_index_entries",
        ["owner_user_id", sa.text("updated_at DESC")],
    )
    op.create_index("ix_variant_index_entries_gene", "variant_index_entries", ["gene"])
    op.create_index("ix_variant_index_entries_variant", "variant_index_entries", ["variant"])
    op.create_index("ix_variant_index_entries_disease", "variant_index_entries", ["disease"])
    op.create_index(
        "ix_variant_index_entries_classification",
        "variant_index_entries",
        ["classification_level"],
    )
    op.create_index(
        "ix_variant_index_entries_review_status",
        "variant_index_entries",
        ["review_status"],
    )
    op.create_index(
        "ix_variant_index_entries_sources",
        "variant_index_entries",
        ["sources"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    """Drop the variant read model."""
    op.drop_table("variant_index_entries")
