"""Local ontology indexes loaded from seed files at start-up.

The indexes are optional by design: a missing or unreadable seed file removes one
local match layer and leaves the existing precise/similarity/MCP chain untouched.
"""

from __future__ import annotations

from pathlib import Path

from loguru import logger

from src.core.tools.fact_chain.ontology import hgnc_loader, hpo_loader, mondo_loader
from src.core.tools.fact_chain.ontology.contracts import OntologyHit, OntologyIndex
from src.core.tools.fact_chain.ontology.ucum_lookup import to_ucum
from src.core.tools.standardization.contracts import EntityType

# Seed file per entity type, relative to the repository's ``database/seeds``.
SEED_FILES: dict[EntityType, str] = {
    EntityType.GENE: "hgnc_complete_set.tsv",
    EntityType.PHENOTYPE: "hp.obo",
    EntityType.DISEASE: "mondo.json",
}

_LOADERS = {
    EntityType.GENE: hgnc_loader.load,
    EntityType.PHENOTYPE: hpo_loader.load,
    EntityType.DISEASE: mondo_loader.load,
}


def load_available_indexes(seed_dir: str | Path, *, version: str = "") -> dict[EntityType, OntologyIndex]:
    """Load every ontology index whose seed file exists and parses.

    Args:
        seed_dir: Directory holding the seed files (``database/seeds``).
        version: Ontology release identifier stored with each hit.

    Returns:
        One index per available entity type; missing or broken seeds are logged
        and skipped so the caller always gets a usable mapping.
    """
    root = Path(seed_dir)
    indexes: dict[EntityType, OntologyIndex] = {}
    for entity_type, filename in SEED_FILES.items():
        path = root / filename
        if not path.exists():
            logger.debug("ontology seed missing for {}: {}", entity_type.value, path)
            continue
        try:
            index = _LOADERS[entity_type](path, version=version)
        except (OSError, ValueError) as exc:
            logger.warning("ontology seed unusable for {} ({}): {}", entity_type.value, path, exc)
            continue
        if index.is_empty:
            logger.warning("ontology seed produced no terms for {}: {}", entity_type.value, path)
            continue
        indexes[entity_type] = index
    return indexes


__all__ = [
    "SEED_FILES",
    "OntologyHit",
    "OntologyIndex",
    "load_available_indexes",
    "to_ucum",
]
