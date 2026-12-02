"""PostgreSQL-backed knowledge-graph repository.

The graph lives in two plain tables (``graph_nodes``, ``graph_edges``) created
by Alembic. Labels are stored as ``text[]`` and properties as ``jsonb`` so the
read paths stay close to the former graph-database model:
name lookups use a lowercased display-name index, and traversals are bounded
breadth-first expansions over indexed ``source_id`` / ``target_id`` columns.

The previous Cypher implementation is intentional history: the workload only
ever needed 1-4 hop neighborhoods plus name lookups, which PostgreSQL handles
at the current scale (hundreds of thousands of rows) without a second service.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.core.tools.graph_retrieval.contracts import (
    GraphEdge,
    GraphNode,
    GraphWriteSummary,
    LiteratureGraphBatch,
    LiteratureGraphEdge,
    LiteratureGraphNode,
    SubgraphContext,
)

GRAPH_LABEL = "Node"
BIOMEDICAL_LABELS: tuple[str, ...] = ("Gene", "Disease", "Variant", "Phenotype")
_PROPERTY_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class PostgresGraphRepository:
    """Read/write access to the ``graph_nodes`` / ``graph_edges`` tables."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    # ── writes ──────────────────────────────────────────────────────────

    async def write_batch(
        self,
        batch: LiteratureGraphBatch,
        chunk_size: int = 500,
    ) -> GraphWriteSummary:
        """Persist a literature graph batch in chunks (idempotent upserts)."""
        nodes_written = 0
        edges_written = 0
        async with self._session_factory() as session:
            for chunk in _chunks(batch.nodes, chunk_size):
                await self._upsert_nodes(session, chunk)
                nodes_written += len(chunk)
            for chunk in _chunks(batch.edges, chunk_size):
                edges_written += await self._upsert_edges(session, chunk)
            await session.commit()
        return {"nodes_written": nodes_written, "edges_written": edges_written}

    async def merge_node(
        self,
        node_id: str,
        labels: tuple[str, ...],
        properties: dict[str, object] | None = None,
    ) -> None:
        """Upsert one node by ``node_id`` (labels are unioned, props merged)."""
        props = _sanitize(properties or {})
        display_name = str(props.get("display_name") or props.get("name") or node_id)
        props.setdefault("display_name", display_name)
        aliases = props.get("aliases")
        aliases_lower = (
            [str(alias).lower() for alias in aliases if alias is not None]
            if isinstance(aliases, list)
            else []
        )
        merged_labels = list(dict.fromkeys([GRAPH_LABEL, *labels]))
        async with self._session_factory() as session:
            await self._upsert_nodes(
                session,
                [
                    {
                        "node_id": node_id,
                        "labels": merged_labels,
                        "display_name": display_name,
                        "display_name_lower": display_name.lower(),
                        "aliases_lower": aliases_lower,
                        "properties": _json(props),
                    }
                ],
            )
            await session.commit()

    async def merge_edge(
        self,
        source_id: str,
        target_id: str,
        rel_type: str,
        properties: dict[str, object] | None = None,
    ) -> None:
        """Upsert one edge by ``(source_id, target_id, rel_type)``."""
        async with self._session_factory() as session:
            await self._upsert_edge_rows(
                session,
                [
                    {
                        "source_id": source_id,
                        "target_id": target_id,
                        "rel_type": rel_type,
                        "properties": _json(_sanitize(properties or {})),
                    }
                ],
            )
            await session.commit()

    async def _upsert_nodes(
        self,
        session: AsyncSession,
        nodes: Sequence[LiteratureGraphNode | Mapping[str, Any]],
    ) -> None:
        if not nodes:
            return
        rows = [
            node if isinstance(node, Mapping) else _node_params(node)  # type: ignore[arg-type]
            for node in nodes
        ]
        await session.execute(
            text(
                "INSERT INTO graph_nodes "
                "  (node_id, labels, display_name, display_name_lower, aliases_lower, properties) "
                "VALUES ("
                "  :node_id, CAST(:labels AS text[]), :display_name, :display_name_lower, "
                "  CAST(:aliases_lower AS text[]), CAST(:properties AS jsonb)"
                ") "
                "ON CONFLICT (node_id) DO UPDATE SET "
                "  labels = ARRAY(SELECT DISTINCT x FROM unnest(graph_nodes.labels || EXCLUDED.labels) AS x), "
                "  display_name = EXCLUDED.display_name, "
                "  display_name_lower = EXCLUDED.display_name_lower, "
                "  aliases_lower = ARRAY("
                "    SELECT DISTINCT x FROM unnest(graph_nodes.aliases_lower || EXCLUDED.aliases_lower) AS x"
                "  ), "
                "  properties = graph_nodes.properties || EXCLUDED.properties"
            ),
            rows,
        )

    async def _upsert_edges(
        self,
        session: AsyncSession,
        edges: Sequence[LiteratureGraphEdge],
    ) -> int:
        if not edges:
            return 0
        rows = [
            {
                "source_id": edge.source_id,
                "target_id": edge.target_id,
                "rel_type": edge.relation_type.value,
                "properties": _json(_sanitize(edge.properties)),
            }
            for edge in edges
        ]
        return await self._upsert_edge_rows(session, rows)

    async def _upsert_edge_rows(self, session: AsyncSession, rows: list[dict[str, Any]]) -> int:
        # Mirror the former ``MATCH (a),(b) MERGE (a)-[r]->(b)`` behaviour, which
        # silently skipped edges whose endpoints were never written.
        await session.execute(
            text(
                "INSERT INTO graph_edges (source_id, target_id, rel_type, properties) "
                "SELECT :source_id, :target_id, :rel_type, CAST(:properties AS jsonb) "
                "WHERE EXISTS (SELECT 1 FROM graph_nodes WHERE node_id = :source_id) "
                "  AND EXISTS (SELECT 1 FROM graph_nodes WHERE node_id = :target_id) "
                "ON CONFLICT (source_id, target_id, rel_type) DO UPDATE SET "
                "  properties = graph_edges.properties || EXCLUDED.properties"
            ),
            rows,
        )
        return len(rows)

    # ── reads ───────────────────────────────────────────────────────────

    async def get_subgraph(
        self,
        seed_node_ids: list[str],
        hops: int = 2,
        limit: int = 200,
    ) -> SubgraphContext:
        """Retrieve a bounded multi-hop subgraph around the seed nodes."""
        if not seed_node_ids:
            return SubgraphContext()
        async with self._session_factory() as session:
            node_ids = await self._expand(session, seed_node_ids, hops, limit)
            nodes = await self._fetch_nodes(session, node_ids, limit)
            edges = await self._fetch_edges(session, [n.node_id for n in nodes])
        return SubgraphContext(nodes=nodes, edges=edges)

    async def get_biomedical_subgraph(
        self,
        seed_node_ids: list[str],
        hops: int = 2,
        limit: int = 200,
    ) -> SubgraphContext:
        """Retrieve a bounded Gene/Variant/Disease/Phenotype subgraph.

        Evidence, Document and ProcessingRun nodes are traversal barriers: they
        are hyper-connected provenance rows, so expanding through them would
        fan out to every context entity of a document.
        """
        if not seed_node_ids:
            return SubgraphContext()
        bounded_limit = max(1, limit)
        async with self._session_factory() as session:
            node_ids = await self._expand(
                session,
                seed_node_ids,
                hops,
                bounded_limit,
                biomedical_only=True,
            )
            nodes = await self._fetch_nodes(session, node_ids, bounded_limit)
            edges = await self._fetch_edges(
                session,
                [n.node_id for n in nodes],
                limit=bounded_limit * 4,
            )
        return SubgraphContext(nodes=nodes, edges=edges)

    async def get_evidence_bridge_subgraph(
        self,
        gene_names: list[str],
        variant_limit: int = 120,
    ) -> SubgraphContext:
        """Retrieve the gene→variant→disease triple bridged by evidence nodes."""
        if not gene_names:
            return SubgraphContext()
        names = [name.lower() for name in gene_names]
        bounded_variants = max(1, variant_limit)
        # ``DISTINCT ON`` over the full evidence fan-out sorted ~116k wide rows
        # for MECP2 and took 38s. Bound the evidence set first, then stream the
        # join; duplicate tuples are collapsed in Python by
        # ``_collapse_evidence_rows``. A 4k-evidence window measured ~1s and
        # still surfaces 24 variants / 5 diseases for MECP2, so coverage stays
        # useful without the sort. The distinct variant count is capped after
        # collapsing to honour ``variant_limit``.
        evidence_limit = max(800, bounded_variants * 33)
        row_limit = evidence_limit * 8
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    "WITH genes AS ("
                    "  SELECT node_id FROM graph_nodes "
                    "  WHERE 'Gene' = ANY(labels) AND display_name_lower = ANY(:names)"
                    "), evidence AS ("
                    "  SELECT s.source_id AS eid, s.target_id AS gid "
                    "  FROM graph_edges s JOIN genes g ON g.node_id = s.target_id "
                    "  WHERE s.rel_type = 'SUPPORTS' "
                    "  LIMIT :evidence_limit"
                    ") "
                    "SELECT g.node_id AS g_id, g.labels AS g_labels, g.properties AS g_props, "
                    "  v.node_id AS v_id, v.labels AS v_labels, v.properties AS v_props, "
                    "  d.node_id AS d_id, d.labels AS d_labels, d.properties AS d_props, "
                    "  COALESCE(mv.properties ->> 'role', '') AS mv_role, "
                    "  COALESCE(md.properties ->> 'role', '') AS md_role, "
                    "  e.properties AS e_props "
                    "FROM evidence "
                    "JOIN graph_nodes g ON g.node_id = evidence.gid "
                    "JOIN graph_edges mv "
                    "  ON mv.source_id = evidence.eid AND mv.rel_type = 'MENTIONS' "
                    "JOIN graph_nodes v ON v.node_id = mv.target_id AND 'Variant' = ANY(v.labels) "
                    "LEFT JOIN graph_edges md "
                    "  ON md.source_id = evidence.eid AND md.rel_type = 'MENTIONS' "
                    "LEFT JOIN graph_nodes d "
                    "  ON d.node_id = md.target_id AND 'Disease' = ANY(d.labels) "
                    "JOIN graph_nodes e ON e.node_id = evidence.eid "
                    "LIMIT :row_limit"
                ),
                {
                    "names": names,
                    "evidence_limit": evidence_limit,
                    "row_limit": row_limit,
                },
            )
            records = [dict(row._mapping) for row in result]
        return _cap_bridge_variants(_collapse_evidence_rows(records), bounded_variants)

    async def find_node_ids_by_name(
        self,
        label: str,
        names: list[str],
        limit: int = 50,
    ) -> list[str]:
        """Find node IDs whose display name or aliases match ``names``."""
        if not names:
            return []
        lowered = [name.lower() for name in names]
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    "SELECT DISTINCT node_id FROM graph_nodes "
                    "WHERE :label = ANY(labels) "
                    "  AND (display_name_lower = ANY(:names) OR aliases_lower && CAST(:names AS text[])) "
                    "ORDER BY node_id "
                    "LIMIT :limit"
                ),
                {"label": label, "names": lowered, "limit": max(1, limit)},
            )
            return [row[0] for row in result]

    async def find_nodes(
        self,
        labels: tuple[str, ...] | None = None,
        property_filter: dict[str, object] | None = None,
        limit: int = 100,
    ) -> list[GraphNode]:
        """Find nodes by label containment and/or property equality."""
        conditions: list[str] = []
        params: dict[str, Any] = {"limit": max(1, limit)}
        if labels:
            conditions.append("labels @> CAST(:labels AS text[])")
            params["labels"] = list(labels)
        if property_filter:
            for index, (key, value) in enumerate(property_filter.items()):
                if not _PROPERTY_KEY.match(key):
                    raise ValueError(f"invalid property key: {key!r}")
                conditions.append(f"properties -> :key_{index} = CAST(:value_{index} AS jsonb)")
                params[f"key_{index}"] = key
                params[f"value_{index}"] = json.dumps(_json_safe(value))
        where = f"WHERE {' AND '.join(conditions)} " if conditions else ""
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    "SELECT node_id, labels, properties FROM graph_nodes "
                    f"{where}ORDER BY node_id LIMIT :limit"
                ),
                params,
            )
            return [_row_to_node(row) for row in result]

    async def _expand(
        self,
        session: AsyncSession,
        seed_node_ids: Iterable[str],
        hops: int,
        limit: int,
        biomedical_only: bool = False,
    ) -> list[str]:
        """Bounded breadth-first expansion over indexed adjacency columns."""
        bounded_limit = max(1, limit)
        seeds = list(dict.fromkeys(seed_node_ids))[:bounded_limit]
        result = await session.execute(
            text("SELECT node_id FROM graph_nodes WHERE node_id = ANY(:ids) ORDER BY node_id"),
            {"ids": seeds},
        )
        visited = [row[0] for row in result][:bounded_limit]
        visited_set = set(visited)
        frontier = list(visited)

        label_clause = " AND n.labels && CAST(:bio AS text[])" if biomedical_only else ""
        neighbour_sql = text(
            "SELECT DISTINCT nbr FROM ("
            "  SELECT target_id AS nbr FROM graph_edges WHERE source_id = ANY(:ids)"
            "  UNION"
            "  SELECT source_id AS nbr FROM graph_edges WHERE target_id = ANY(:ids)"
            ") x JOIN graph_nodes n ON n.node_id = x.nbr "
            f"WHERE TRUE{label_clause} "
            "ORDER BY nbr LIMIT :cap"
        )

        for _ in range(max(0, hops)):
            if not frontier or len(visited) >= bounded_limit:
                break
            params: dict[str, Any] = {"ids": frontier, "cap": bounded_limit}
            if biomedical_only:
                params["bio"] = list(BIOMEDICAL_LABELS)
            result = await session.execute(neighbour_sql, params)
            room = bounded_limit - len(visited)
            new_ids = [row[0] for row in result if row[0] not in visited_set][:room]
            if not new_ids:
                break
            visited.extend(new_ids)
            visited_set.update(new_ids)
            frontier = new_ids
        return visited

    async def _fetch_nodes(
        self,
        session: AsyncSession,
        node_ids: Sequence[str],
        limit: int,
    ) -> list[GraphNode]:
        if not node_ids:
            return []
        result = await session.execute(
            text(
                "SELECT node_id, labels, properties FROM graph_nodes "
                "WHERE node_id = ANY(:ids) ORDER BY node_id LIMIT :limit"
            ),
            {"ids": list(node_ids), "limit": max(1, limit)},
        )
        return [_row_to_node(row) for row in result]

    async def _fetch_edges(
        self,
        session: AsyncSession,
        node_ids: Sequence[str],
        limit: int | None = None,
    ) -> list[GraphEdge]:
        if not node_ids:
            return []
        params: dict[str, Any] = {"ids": list(node_ids)}
        limit_clause = ""
        if limit is not None:
            limit_clause = " LIMIT :limit"
            params["limit"] = max(1, limit)
        result = await session.execute(
            text(
                "SELECT DISTINCT source_id, target_id, rel_type, properties "
                "FROM graph_edges "
                "WHERE source_id = ANY(:ids) AND target_id = ANY(:ids)"
                f" ORDER BY source_id, target_id, rel_type{limit_clause}"
            ),
            params,
        )
        return [
            GraphEdge(
                source_id=row.source_id,
                target_id=row.target_id,
                rel_type=row.rel_type,
                properties=dict(row.properties or {}),
            )
            for row in result
        ]


def _collapse_evidence_rows(records: Sequence[Mapping[str, Any]]) -> SubgraphContext:
    """Collapse evidence rows into gene→variant/disease edges with counts."""
    nodes: dict[str, GraphNode] = {}
    edge_counts: dict[tuple[str, str, str], int] = {}
    edge_payloads: dict[tuple[str, str, str], dict[str, object]] = {}

    def add_node(prefix: str, record: Mapping[str, Any]) -> str | None:
        node_id = record.get(f"{prefix}_id")
        if node_id is None:
            return None
        if node_id not in nodes:
            nodes[str(node_id)] = GraphNode(
                node_id=str(node_id),
                labels=tuple(record.get(f"{prefix}_labels") or ()),
                properties=dict(record.get(f"{prefix}_props") or {}),
            )
        return str(node_id)

    def add_payload(
        source: str | None,
        target: str | None,
        relation: str,
        properties: dict[str, object],
    ) -> None:
        if source is None or target is None:
            return
        key = (source, target, relation)
        edge_counts[key] = edge_counts.get(key, 0) + 1
        payload = edge_payloads.setdefault(key, {})
        for name, value in properties.items():
            if value and not payload.get(name):
                payload[name] = value

    for record in records:
        gene_id = add_node("g", record)
        variant_id = add_node("v", record)
        disease_id = add_node("d", record)
        evidence_props = record.get("e_props") or {}
        common: dict[str, object] = {"source": evidence_props.get("source_db") or "literature"}
        for key in ("classification", "significance"):
            value = evidence_props.get(key)
            if value:
                common[key] = value
        add_payload(
            gene_id,
            variant_id,
            "HAS_REPORTED_VARIANT",
            {**common, "role": record.get("mv_role") or "target"},
        )
        add_payload(
            variant_id,
            disease_id,
            "LITERATURE_VARIANT_DISEASE",
            {**common, "role": record.get("md_role") or "context"},
        )
        add_payload(
            gene_id,
            disease_id,
            "LITERATURE_GENE_DISEASE",
            {**common, "role": record.get("md_role") or "context"},
        )

    edges = [
        GraphEdge(
            source_id=source,
            target_id=target,
            rel_type=relation,
            properties={**edge_payloads.get((source, target, relation), {}), "evidence_count": count},
        )
        for (source, target, relation), count in edge_counts.items()
    ]
    return SubgraphContext(nodes=list(nodes.values()), edges=edges)


def _cap_bridge_variants(context: SubgraphContext, limit: int) -> SubgraphContext:
    """Keep at most ``limit`` distinct variant nodes from a collapsed bridge."""
    kept: set[str] = set()
    variants = 0
    for node in context.nodes:
        if "Variant" in node.labels:
            if variants >= limit:
                continue
            variants += 1
        kept.add(node.node_id)
    edges = [edge for edge in context.edges if edge.source_id in kept and edge.target_id in kept]
    incident = {node_id for edge in edges for node_id in (edge.source_id, edge.target_id)}
    nodes = [node for node in context.nodes if node.node_id in incident]
    return SubgraphContext(nodes=nodes, edges=edges)


def _node_params(node: LiteratureGraphNode) -> dict[str, Any]:
    """Build one upsert row, mirroring the graph node parameter shape."""
    properties = _sanitize(node.properties)
    properties.setdefault("display_name", node.display_name)
    aliases = properties.get("aliases")
    aliases_lower = (
        [str(alias).lower() for alias in aliases if alias is not None] if isinstance(aliases, list) else []
    )
    return {
        "node_id": node.node_id,
        "labels": [GRAPH_LABEL, node.entity_type.value],
        "display_name": node.display_name,
        "display_name_lower": node.display_name.lower(),
        "aliases_lower": aliases_lower,
        "properties": _json(properties),
    }


def _row_to_node(row: Any) -> GraphNode:
    properties = dict(row.properties or {})
    properties.setdefault("display_name", properties.get("display_name", ""))
    return GraphNode(
        node_id=row.node_id,
        labels=tuple(row.labels or ()),
        properties=properties,
    )


def _sanitize(properties: Mapping[str, object]) -> dict[str, object]:
    """Drop nulls and coerce values into JSON-safe primitives."""
    result: dict[str, object] = {}
    for key, value in properties.items():
        if value is None:
            continue
        result[key] = _json_safe(value)
    return result


def _json_safe(value: object) -> object:
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value if item is not None]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items() if v is not None}
    return str(value)


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _chunks(items: Sequence[Any], size: int) -> list[Sequence[Any]]:
    if size <= 0:
        raise ValueError("chunk_size must be positive")
    return [items[index : index + size] for index in range(0, len(items), size)]
