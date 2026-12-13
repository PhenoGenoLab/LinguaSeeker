"""HGNC loader: official gene-symbol download -> local ontology index.

Shares the parsers used by the gene rule (``rules/gene.py``) so a symbol is
recognised identically in extraction and in standardization.
"""

from __future__ import annotations

from pathlib import Path

from src.core.tools.fact_chain.ontology.contracts import OntologyHit, OntologyIndex
from src.core.tools.fact_chain.rules.gene import load_hgnc_index
from src.core.tools.standardization.contracts import EntityType


def load(path: str | Path, *, version: str = "") -> OntologyIndex:
    """Load ``hgnc_complete_set.tsv`` into an ontology index.

    Args:
        path: Path to the HGNC complete set TSV.
        version: Ontology release identifier stored with each hit.

    Returns:
        An index whose approved symbols are exact matches and whose aliases and
        previous symbols resolve to the approved entry.
    """
    source = str(path)
    index = load_hgnc_index(path)
    exact: dict[str, OntologyHit] = {}
    for symbol, hgnc_id in index.symbols.items():
        hit = OntologyHit(
            ontology_id=hgnc_id or f"HGNC:{symbol}",
            label=symbol,
            match_type="exact",
            source=source,
        )
        exact[" ".join(symbol.casefold().split())] = hit
    aliases: dict[str, OntologyHit] = {}
    for alias, approved in index.aliases.items():
        hit = exact.get(" ".join(approved.casefold().split()))
        if hit is None:
            continue
        aliases[" ".join(alias.casefold().split())] = OntologyHit(
            ontology_id=hit.ontology_id,
            label=hit.label,
            match_type="alias",
            source=source,
        )
    return OntologyIndex(entity_type=EntityType.GENE, source=source, version=version, exact=exact, aliases=aliases)


__all__ = ["load"]
