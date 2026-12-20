"""MONDO loader: ``mondo.json`` -> local disease index.

The accepted shape is the obographs-style JSON that Mondo publishes
(``graphs[0].nodes[]`` with ``id``, ``lbl``, ``meta.synonyms`` and
``meta.deprecated``). Unknown shapes are skipped rather than guessed, so a broken
download degrades to "no local disease matches" instead of wrong mappings.
"""

from __future__ import annotations

from pathlib import Path

from src.core.tools.fact_chain.ontology.contracts import OntologyHit, OntologyIndex
from src.core.tools.standardization.contracts import EntityType

DISEASE_PREFIX = "MONDO:"
# Mondo's obographs release uses full OBO IRIs; the index keys CURIEs.
OBO_IRI_PREFIX = "http://purl.obolibrary.org/obo/"


def load(path: str | Path, *, version: str = "") -> OntologyIndex:
    """Load a Mondo obographs JSON file into a disease index."""
    import json

    source = str(path)
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    exact: dict[str, OntologyHit] = {}
    aliases: dict[str, OntologyHit] = {}
    for node in _nodes(payload):
        identifier = _curie(str(node.get("id") or ""))
        label = str(node.get("lbl") or "").strip()
        if not identifier.startswith(DISEASE_PREFIX) or not label:
            continue
        meta = node.get("meta") or {}
        if meta.get("deprecated") or node.get("deprecated"):
            continue
        hit = OntologyHit(
            ontology_id=identifier,
            label=label,
            match_type="exact",
            source=source,
        )
        exact.setdefault(_key(label), hit)
        for synonym in meta.get("synonyms") or []:
            text = str((synonym or {}).get("val") or "").strip()
            if not text:
                continue
            aliases.setdefault(
                _key(text),
                OntologyHit(
                    ontology_id=identifier,
                    label=label,
                    match_type="alias",
                    source=source,
                ),
            )
    return OntologyIndex(entity_type=EntityType.DISEASE, source=source, version=version, exact=exact, aliases=aliases)


def _curie(identifier: str) -> str:
    """Map an OBO IRI to its CURIE form (``.../MONDO_0007254`` -> ``MONDO:0007254``)."""
    if identifier.startswith(OBO_IRI_PREFIX):
        local = identifier[len(OBO_IRI_PREFIX) :]
        prefix, _, rest = local.partition("_")
        if rest:
            return f"{prefix}:{rest}"
    return identifier


def _nodes(payload: object) -> list[dict[str, object]]:
    graphs = payload.get("graphs") if isinstance(payload, dict) else None
    if not isinstance(graphs, list):
        return []
    nodes: list[dict[str, object]] = []
    for graph in graphs:
        if not isinstance(graph, dict):
            continue
        entries = graph.get("nodes")
        if isinstance(entries, list):
            nodes.extend(entry for entry in entries if isinstance(entry, dict))
    return nodes


def _key(text: str) -> str:
    return " ".join(text.casefold().split())


__all__ = ["DISEASE_PREFIX", "OBO_IRI_PREFIX", "load"]
