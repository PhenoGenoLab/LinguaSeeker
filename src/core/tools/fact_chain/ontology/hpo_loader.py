"""HPO loader: ``hp.obo`` -> local phenotype index.

Only the parts that matter for exact matching are read: term id, name, ``alt_id``
and synonyms with their scope. Synonyms marked ``EXACT`` are aliases; broader and
related synonyms are deliberately excluded because they change meaning.
"""

from __future__ import annotations

from pathlib import Path
import re

from src.core.tools.fact_chain.ontology.contracts import OntologyHit, OntologyIndex
from src.core.tools.standardization.contracts import EntityType

_SYNONYM_PATTERN = re.compile(r'^synonym:\s+"(?P<text>[^"]+)"\s+(?P<scope>[A-Z]+)')

EXACT_SCOPES: frozenset[str] = frozenset({"EXACT"})


def load(path: str | Path, *, version: str = "") -> OntologyIndex:
    """Load an OBO file into a phenotype index.

    Args:
        path: Path to ``hp.obo`` (obsolete/alternate ids are used as aliases).
        version: Ontology release identifier stored with each hit.

    Returns:
        An index keyed by lower-cased term names and exact synonyms.
    """
    source = str(path)
    exact: dict[str, OntologyHit] = {}
    aliases: dict[str, OntologyHit] = {}
    term: dict[str, list[str]] | None = None

    def flush() -> None:
        if not term:
            return
        identifiers = term.get("id") or []
        names = term.get("name") or []
        if not identifiers or not names:
            return
        hit = OntologyHit(ontology_id=identifiers[0], label=names[0], match_type="exact", source=source)
        exact.setdefault(_key(names[0]), hit)
        for synonym in term.get("synonym", []):
            aliases.setdefault(
                _key(synonym),
                OntologyHit(
                    ontology_id=hit.ontology_id,
                    label=hit.label,
                    match_type="alias",
                    source=source,
                ),
            )
        for alternate in term.get("alt_id", []):
            aliases.setdefault(
                _key(alternate),
                OntologyHit(
                    ontology_id=hit.ontology_id,
                    label=hit.label,
                    match_type="previous_symbol",
                    source=source,
                ),
            )

    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped == "[Term]":
                flush()
                term = {}
                continue
            if stripped.startswith("["):
                flush()
                term = None
                continue
            if term is None or not stripped:
                continue
            if stripped.startswith("id: "):
                term.setdefault("id", []).append(stripped[4:].strip())
            elif stripped.startswith("name: "):
                term.setdefault("name", []).append(stripped[6:].strip())
            elif stripped.startswith("alt_id: "):
                term.setdefault("alt_id", []).append(stripped[8:].strip())
            else:
                match = _SYNONYM_PATTERN.match(stripped)
                if match and match.group("scope") in EXACT_SCOPES:
                    term.setdefault("synonym", []).append(match.group("text").strip())
    flush()
    return OntologyIndex(entity_type=EntityType.PHENOTYPE, source=source, version=version, exact=exact, aliases=aliases)


def _key(text: str) -> str:
    return " ".join(text.casefold().split())


__all__ = ["load"]
