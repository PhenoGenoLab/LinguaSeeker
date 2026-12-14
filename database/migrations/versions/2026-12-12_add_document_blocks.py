"""document_blocks: deterministic evidence anchors for the fact chain

Stores one row per parsed layout block so a fact quote can be traced back to
``(document_id, page_number, block_index)`` and to the parser version that
produced the text. Rows are upserted on the position key, which makes repeated
parses of the same document idempotent.

Revision ID: document_blocks_20261212
Revises: variant_index_20261201
Create Date: 2026-12-12
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "document_blocks_20261212"
down_revision: Union[str, None] = "variant_index_20261201"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the document block table and its position key."""
    op.create_table(
        "document_blocks",
        sa.Column("block_id", sa.String(length=64), primary_key=True),
        sa.Column("document_id", sa.String(length=128), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("block_index", sa.Integer(), nullable=False),
        sa.Column("block_type", sa.String(length=32), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("bbox", postgresql.JSONB(), nullable=True),
        sa.Column("section_heading", sa.Text(), nullable=True),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("pipeline_version", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "document_id",
            "page_number",
            "block_index",
            name="uq_document_blocks_position",
        ),
    )
    op.create_index(
        "ix_document_blocks_document_page",
        "document_blocks",
        ["document_id", "page_number"],
    )


def downgrade() -> None:
    """Drop the document block table."""
    op.drop_index("ix_document_blocks_document_page", table_name="document_blocks")
    op.drop_table("document_blocks")
