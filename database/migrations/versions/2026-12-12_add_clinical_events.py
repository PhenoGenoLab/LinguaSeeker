"""clinical_events and event_relations: the patient timeline

Clinical events group source facts into timeline nodes (admission, diagnostic
test, diagnosis, treatment start, follow-up ...). Relations keep the ordering
evidence: a ``BEFORE`` edge only exists when both events carry comparable
calendar values, an ``AFTER`` edge only when a relative expression was anchored.

Revision ID: clinical_events_20261212
Revises: document_blocks_20261212
Create Date: 2026-12-12
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "clinical_events_20261212"
down_revision: Union[str, None] = "document_blocks_20261212"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the clinical event and event relation tables."""
    op.create_table(
        "clinical_events",
        sa.Column("event_id", sa.String(length=32), primary_key=True),
        sa.Column("document_id", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("subject_id", sa.String(length=64), nullable=True),
        # Stored as JSONB (not TEXT[]): the timeline only reads and writes the
        # list wholesale, and JSONB keeps the table portable for unit tests.
        sa.Column(
            "fact_ids",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("time_type", sa.String(length=16), nullable=True),
        sa.Column("time_value", sa.String(length=64), nullable=True),
        sa.Column("anchor_event_id", sa.String(length=32), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("pipeline_version", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_clinical_events_document_type",
        "clinical_events",
        ["document_id", "event_type"],
    )

    op.create_table(
        "event_relations",
        sa.Column(
            "relation_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "source_event_id",
            sa.String(length=32),
            sa.ForeignKey("clinical_events.event_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "target_event_id",
            sa.String(length=32),
            sa.ForeignKey("clinical_events.event_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("relation_type", sa.String(length=32), nullable=False),
        sa.UniqueConstraint(
            "source_event_id",
            "target_event_id",
            "relation_type",
            name="uq_event_relations_edge",
        ),
    )


def downgrade() -> None:
    """Drop the event relation and clinical event tables."""
    op.drop_table("event_relations")
    op.drop_index("ix_clinical_events_document_type", table_name="clinical_events")
    op.drop_table("clinical_events")
