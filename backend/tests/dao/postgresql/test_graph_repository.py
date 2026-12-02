"""Unit tests for the PostgreSQL knowledge-graph repository.

The SQL itself runs against PostgreSQL in deployment; these tests pin the
repository logic that is easy to regress without a database: BFS expansion and
deduplication, node/edge mapping, evidence-bridge collapsing and parameter
hardening.
"""

from __future__ import annotations

from typing import Any

import pytest

from src.dao.postgresql.graph_repository import (
    PostgresGraphRepository,
    _cap_bridge_variants,
    _chunks,
    _collapse_evidence_rows,
    _node_params,
)
from src.core.tools.graph_retrieval.contracts import (
    GraphEdge,
    GraphEntityType,
    GraphNode,
    LiteratureGraphNode,
    SubgraphContext,
)


class _Row(dict):
    """dict with attribute access, mimicking SQLAlchemy Row."""

    @property
    def _mapping(self) -> dict[str, Any]:
        return dict(self)

    def __getitem__(self, key: object) -> Any:
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)

    def __getattr__(self, item: str) -> Any:
        try:
            return self[item]
        except KeyError as exc:  # pragma: no cover - defensive
            raise AttributeError(item) from exc


class _Result:
    def __init__(self, rows: list[_Row]) -> None:
        self._rows = rows

    def __iter__(self):
        return iter(self._rows)


class _FakeSession:
    def __init__(self, graph: dict[str, Any]) -> None:
        self._graph = graph
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def __aenter__(self) -> "_FakeSession":
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def execute(self, statement: Any, params: dict[str, Any] | None = None) -> _Result:
        sql = str(statement)
        params = params or {}
        self.calls.append((sql, params))
        nodes: dict[str, dict[str, Any]] = self._graph["nodes"]
        edges: list[dict[str, Any]] = self._graph["edges"]

        if "SELECT node_id FROM graph_nodes WHERE node_id = ANY" in sql:
            return _Result([_Row(node_id=node_id) for node_id in params["ids"] if node_id in nodes])
        if "SELECT DISTINCT nbr" in sql:
            neighbours = {
                edge["target_id"] if edge["source_id"] in params["ids"] else edge["source_id"]
                for edge in edges
                if edge["source_id"] in params["ids"] or edge["target_id"] in params["ids"]
            }
            neighbours = {n for n in neighbours if n in nodes}
            if params.get("bio"):
                neighbours = {n for n in neighbours if set(nodes[n]["labels"]) & set(params["bio"])}
            return _Result([_Row(nbr=n) for n in sorted(neighbours)][: params["cap"]])
        if "SELECT node_id, labels, properties FROM graph_nodes" in sql:
            wanted = [n for n in params.get("ids", []) if n in nodes]
            return _Result(
                [
                    _Row(node_id=n, labels=nodes[n]["labels"], properties=nodes[n]["properties"])
                    for n in sorted(wanted)[: params.get("limit", len(wanted))]
                ]
            )
        if "SELECT DISTINCT source_id, target_id, rel_type, properties" in sql:
            wanted = set(params["ids"])
            rows = [_Row(**edge) for edge in edges if edge["source_id"] in wanted and edge["target_id"] in wanted]
            rows.sort(key=lambda row: (row["source_id"], row["target_id"], row["rel_type"]))
            if "limit" in params:
                rows = rows[: params["limit"]]
            return _Result(rows)
        raise AssertionError(f"unexpected SQL: {sql}")


def _graph() -> dict[str, Any]:
    nodes = {
        "gene:GLA": {"labels": ["Node", "Gene"], "properties": {"display_name": "GLA"}},
        "disease:fabry": {"labels": ["Node", "Disease"], "properties": {"display_name": "Fabry"}},
        "phenotype:angiokeratoma": {
            "labels": ["Node", "Phenotype"],
            "properties": {"display_name": "Angiokeratoma"},
        },
        "gene:UNRELATED": {"labels": ["Node", "Gene"], "properties": {"display_name": "UNRELATED"}},
    }
    edges = [
        {"source_id": "gene:GLA", "target_id": "disease:fabry", "rel_type": "ASSOCIATED_WITH", "properties": {}},
        {
            "source_id": "disease:fabry",
            "target_id": "phenotype:angiokeratoma",
            "rel_type": "HAS_PHENOTYPE",
            "properties": {},
        },
        {
            "source_id": "gene:UNRELATED",
            "target_id": "phenotype:angiokeratoma",
            "rel_type": "HAS_PHENOTYPE",
            "properties": {},
        },
    ]
    return {"nodes": nodes, "edges": edges}


def _repository(graph: dict[str, Any]) -> tuple[PostgresGraphRepository, _FakeSession]:
    session = _FakeSession(graph)

    def factory() -> _FakeSession:
        return session

    return PostgresGraphRepository(factory), session  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_get_subgraph_expands_two_hops_and_keeps_internal_edges() -> None:
    repository, _ = _repository(_graph())

    result = await repository.get_subgraph(["gene:GLA"], hops=2, limit=10)

    assert [node.node_id for node in result.nodes] == [
        "disease:fabry",
        "gene:GLA",
        "phenotype:angiokeratoma",
    ]
    assert {(edge.source_id, edge.target_id) for edge in result.edges} == {
        ("gene:GLA", "disease:fabry"),
        ("disease:fabry", "phenotype:angiokeratoma"),
    }


@pytest.mark.asyncio
async def test_get_subgraph_returns_empty_for_unknown_seed() -> None:
    repository, session = _repository(_graph())

    result = await repository.get_subgraph(["gene:missing"], hops=2, limit=10)

    assert result.nodes == [] and result.edges == []
    assert all("SELECT DISTINCT nbr" not in sql for sql, _ in session.calls)


@pytest.mark.asyncio
async def test_get_biomedical_subgraph_skips_non_biomedical_labels() -> None:
    graph = _graph()
    graph["nodes"]["evidence:1"] = {
        "labels": ["Node", "Evidence"],
        "properties": {"display_name": "Evidence 1"},
    }
    graph["edges"].append(
        {"source_id": "evidence:1", "target_id": "gene:GLA", "rel_type": "SUPPORTS", "properties": {}}
    )
    repository, _ = _repository(graph)

    result = await repository.get_biomedical_subgraph(["gene:GLA"], hops=1, limit=10)

    assert "evidence:1" not in {node.node_id for node in result.nodes}


@pytest.mark.asyncio
async def test_get_biomedical_subgraph_without_seeds_skips_queries() -> None:
    repository, session = _repository(_graph())

    result = await repository.get_biomedical_subgraph([])

    assert result.nodes == [] and result.edges == []
    assert session.calls == []


def test_evidence_bridge_collapses_rows_and_merges_metadata() -> None:
    gene = {"g_id": "gene:GLA", "g_labels": ["Node", "Gene"], "g_props": {"display_name": "GLA"}}
    variant = {"v_id": "variant:p.Gly35Arg", "v_labels": ["Node", "Variant"], "v_props": {}}
    disease = {"d_id": "disease:fabry", "d_labels": ["Node", "Disease"], "d_props": {}}
    rows = [
        {
            **gene,
            **variant,
            **disease,
            "mv_role": "target",
            "md_role": "context",
            "e_props": {"classification": "pathogenic", "source_db": "literature", "significance": ""},
        },
        {
            **gene,
            **variant,
            **disease,
            "mv_role": "target",
            "md_role": "context",
            "e_props": {"source_db": "literature", "significance": "severe"},
        },
    ]

    context = _collapse_evidence_rows(rows)

    edges = {(edge.source_id, edge.target_id, edge.rel_type): edge for edge in context.edges}
    gene_variant = edges[("gene:GLA", "variant:p.Gly35Arg", "HAS_REPORTED_VARIANT")]
    assert gene_variant.properties["evidence_count"] == 2
    assert gene_variant.properties["role"] == "target"
    assert gene_variant.properties["classification"] == "pathogenic"
    assert gene_variant.properties["significance"] == "severe"
    assert {node.node_id for node in context.nodes} == {"gene:GLA", "variant:p.Gly35Arg", "disease:fabry"}


def test_node_params_lowercases_labels_and_aliases() -> None:
    node = LiteratureGraphNode(
        node_id="gene:GLA",
        entity_type=GraphEntityType.GENE,
        display_name="GLA",
        properties={"aliases": ["Alpha-Gal A", None]},
    )

    params = _node_params(node)

    assert params["labels"] == ["Node", "Gene"]
    assert params["display_name_lower"] == "gla"
    assert params["aliases_lower"] == ["alpha-gal a"]
    assert params["properties"].startswith("{")


@pytest.mark.asyncio
async def test_find_nodes_rejects_invalid_property_key() -> None:
    repository, _ = _repository(_graph())

    with pytest.raises(ValueError):
        await repository.find_nodes(property_filter={"bad-key; drop": "x"})


def test_chunks_rejects_non_positive_size() -> None:
    with pytest.raises(ValueError):
        _chunks([1, 2, 3], 0)


def test_cap_bridge_variants_limits_variant_nodes_and_edges() -> None:
    nodes = [
        GraphNode("gene:GLA", ("Node", "Gene"), {}),
        GraphNode("variant:1", ("Node", "Variant"), {}),
        GraphNode("variant:2", ("Node", "Variant"), {}),
        GraphNode("disease:fabry", ("Node", "Disease"), {}),
    ]
    edges = [
        GraphEdge("gene:GLA", "variant:1", "HAS_REPORTED_VARIANT", {}),
        GraphEdge("gene:GLA", "variant:2", "HAS_REPORTED_VARIANT", {}),
        GraphEdge("variant:1", "disease:fabry", "LITERATURE_VARIANT_DISEASE", {}),
    ]

    capped = _cap_bridge_variants(SubgraphContext(nodes=nodes, edges=edges), 1)

    assert {node.node_id for node in capped.nodes} == {"gene:GLA", "variant:1", "disease:fabry"}
    assert [(edge.source_id, edge.target_id) for edge in capped.edges] == [
        ("gene:GLA", "variant:1"),
        ("variant:1", "disease:fabry"),
    ]
