"""Local-first entity matcher: offline ontology lookup before any network call.

The matcher sits in front of the existing precise -> cross-lingual -> similarity
-> MCP chain. A local exact or alias hit is authoritative: it comes from the
official HGNC/HPO/MONDO release, so no embedding, rerank or MCP call is made. A
miss delegates unchanged, which keeps every existing matcher behaviour intact.
"""

from __future__ import annotations

from src.core.tools.fact_chain.ontology.contracts import OntologyIndex
from src.core.tools.standardization.contracts import (
    EntityMatch,
    EntityMatcher,
    EntityType,
    MatchMethod,
    MatchStatus,
    StandardizationCandidate,
)


class LocalOntologyMatcher:
    """Resolve gene, phenotype and disease mentions from local indexes."""

    def __init__(self, indexes: dict[EntityType, OntologyIndex], fallback: EntityMatcher) -> None:
        self._indexes = {entity_type: index for entity_type, index in indexes.items() if not index.is_empty}
        self._fallback = fallback

    @property
    def loaded_entity_types(self) -> tuple[EntityType, ...]:
        return tuple(sorted(self._indexes, key=lambda entity_type: entity_type.value))

    async def match(self, candidate: StandardizationCandidate) -> EntityMatch:
        """Return a local match when possible, otherwise the downstream result."""
        local = self._local_match(candidate)
        if local is not None:
            return local
        return await self._fallback.match(candidate)

    def _local_match(self, candidate: StandardizationCandidate) -> EntityMatch | None:
        index = self._indexes.get(candidate.entity_type)
        if index is None:
            return None
        hits = index.lookup(candidate.raw_text)
        if not hits:
            return None
        hit = hits[0]
        return EntityMatch(
            candidate=candidate,
            status=MatchStatus.STANDARDIZED,
            external_id=hit.ontology_id,
            display_name=hit.label,
            match_method=MatchMethod.PRECISE,
            rationale=f"local_{hit.match_type}:{index.source}",
            raw_payload={
                "source": index.source,
                "match_type": hit.match_type,
                "ontology_version": index.version,
            },
        )


__all__ = ["LocalOntologyMatcher"]
