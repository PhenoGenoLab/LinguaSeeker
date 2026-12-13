"""Typed contracts for the local ontology indexes.

Every loader (HGNC, HPO, MONDO) returns the same ``OntologyIndex`` shape, so the
local matcher never learns a format. Indexes are built once at start-up from seed
files and are read-only afterwards.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from src.core.tools.standardization.contracts import EntityType

MatchType = Literal["exact", "alias", "previous_symbol"]


@dataclass(frozen=True)
class OntologyHit:
    """One resolved ontology term for a piece of source text."""

    ontology_id: str
    label: str
    match_type: MatchType
    source: str


@dataclass(frozen=True)
class OntologyIndex:
    """Read-only lookup over one ontology's labels and alternates."""

    entity_type: EntityType
    source: str
    version: str = ""
    exact: dict[str, OntologyHit] = field(default_factory=dict)
    aliases: dict[str, OntologyHit] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.exact) + len(self.aliases)

    @property
    def is_empty(self) -> bool:
        return not self.exact and not self.aliases

    def lookup_exact(self, text: str) -> list[OntologyHit]:
        """Return exact-label matches for ``text`` (case-insensitive)."""
        hit = self.exact.get(_normalise(text))
        return [hit] if hit is not None else []

    def lookup_alias(self, text: str) -> list[OntologyHit]:
        """Return alias / alternate-identifier matches for ``text``."""
        hit = self.aliases.get(_normalise(text))
        return [hit] if hit is not None else []

    def lookup(self, text: str) -> list[OntologyHit]:
        """Exact first, then alias: the order a curation workflow expects."""
        return self.lookup_exact(text) or self.lookup_alias(text)


def _normalise(text: str) -> str:
    return " ".join(text.casefold().split())


__all__ = ["MatchType", "OntologyHit", "OntologyIndex"]
