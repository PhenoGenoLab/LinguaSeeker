"""knowledge-graph tables on PostgreSQL

Replaces the Neo4j graph store with two relational tables. Labels are kept as
``text[]`` and node/edge properties as ``jsonb`` so the existing GraphRAG
contracts (``GraphNode``/``GraphEdge``/``SubgraphContext``) map one-to-one.

Revision ID: graph_tables_20261130
Revises: api_v2_batch_agent_jobs_20261124
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "graph_tables_20261130"
down_revision: Union[str, None] = "api_v2_batch_agent_jobs_20261124"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the graph node/edge tables and read-path indexes."""
    op.create_table(
        "graph_nodes",
        sa.Column("node_id", sa.Text(), primary_key=True),
        sa.Column(
            "labels",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column("display_name", sa.Text(), nullable=False, server_default=""),
        sa.Column("display_name_lower", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "aliases_lower",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column(
            "properties",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.create_index(
        "ix_graph_nodes_display_name_lower",
        "graph_nodes",
        ["display_name_lower"],
    )
    op.create_index(
        "ix_graph_nodes_labels",
        "graph_nodes",
        ["labels"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_graph_nodes_aliases_lower",
        "graph_nodes",
        ["aliases_lower"],
        postgresql_using="gin",
    )

    op.create_table(
        "graph_edges",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("source_id", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Text(), nullable=False),
        sa.Column("rel_type", sa.Text(), nullable=False),
        sa.Column(
            "properties",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.UniqueConstraint(
            "source_id",
            "target_id",
            "rel_type",
            name="uq_graph_edges_triple",
        ),
    )
    op.create_index("ix_graph_edges_source_id", "graph_edges", ["source_id"])
    op.create_index("ix_graph_edges_target_id", "graph_edges", ["target_id"])
    op.create_index("ix_graph_edges_rel_type", "graph_edges", ["rel_type"])


def downgrade() -> None:
    """Drop the graph tables."""
    op.drop_table("graph_edges")
    op.drop_table("graph_nodes")
