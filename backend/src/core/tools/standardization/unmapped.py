"""Unmapped-reason classification for entities that found no ontology match.

"Unmapped" is not a diagnosis. A curation team triages differently depending on
whether the mention is an abbreviation, a spelling variant, a language gap or a
genuine ontology gap, so every unmapped match carries one of those reasons.
"""

from __future__ import annotations

import re
import unicodedata

from src.core.tools.standardization.contracts import EntityType, StandardizationCandidate

UNMAPPED_ABBREVIATION = "abbreviation"
UNMAPPED_NONSTANDARD_TERM = "nonstandard_term"
UNMAPPED_LANGUAGE_GAP = "language_gap"
UNMAPPED_UNSUPPORTED_ENTITY_TYPE = "unsupported_entity_type"
UNMAPPED_ONTOLOGY_GAP = "ontology_gap"

NON_LATIN_SCRIPTS: tuple[str, ...] = ("CJK", "HIRAGANA", "KATAKANA", "HANGUL", "CYRILLIC", "ARABIC")
_SUPPORTED_ENTITY_TYPES: frozenset[EntityType] = frozenset(EntityType)
_ABBREVIATION_PATTERN = re.compile(r"^[A-Z\u00c0-\u00dd0-9][A-Z\u00c0-\u00dd0-9./-]{1,9}$")
_SPELLING_NOISE = re.compile(r"[_|]+|\s{2,}|\d{2,}[A-Za-z]")


def _is_abbreviation(text: str) -> bool:
    stripped = text.strip()
    if len(stripped.split()) > 1:
        return bool(_ABBREVIATION_PATTERN.match(stripped)) and stripped.isupper()
    return bool(_ABBREVIATION_PATTERN.match(stripped)) and not stripped[0].islower()


def _is_nonstandard_spelling(text: str) -> bool:
    stripped = text.strip()
    if _SPELLING_NOISE.search(stripped):
        return True
    # A leading separator, trailing punctuation runs or mixed case inside a word
    # all indicate an OCR artefact rather than a term the ontology is missing.
    return any(part[:1] in "-./,;:" for part in stripped.split() if part)


def _is_non_latin(text: str) -> bool:
    return any(unicodedata.name(char, "").startswith(NON_LATIN_SCRIPTS) for char in text)


def _language_is_portuguese(text: str) -> bool:
    """Portuguese/Spanish accents: the ontology label set is English."""
    return any(unicodedata.combining(char) == 0 and char in "áàâãéêíóôõúüçñÁÀÂÃÉÊÍÓÔÕÚÜÇÑ" for char in text)


def _entity_type_unsupported(candidate: StandardizationCandidate) -> bool:
    return candidate.entity_type not in _SUPPORTED_ENTITY_TYPES


def classify_unmapped_reason(candidate: StandardizationCandidate, text: str) -> str:
    """Classify why ``text`` could not be mapped.

    Order matters: an abbreviation that is also accented is still an abbreviation,
    and an unsupported entity type explains the miss before any text heuristic.

    Args:
        candidate: The standardization candidate that failed every matcher.
        text: The mention text as written in the source.

    Returns:
        One of the ``UNMAPPED_*`` reason codes.
    """
    if _entity_type_unsupported(candidate):
        return UNMAPPED_UNSUPPORTED_ENTITY_TYPE
    if _is_abbreviation(text):
        return UNMAPPED_ABBREVIATION
    if _is_nonstandard_spelling(text):
        return UNMAPPED_NONSTANDARD_TERM
    if _is_non_latin(text) or _language_is_portuguese(text):
        return UNMAPPED_LANGUAGE_GAP
    return UNMAPPED_ONTOLOGY_GAP


__all__ = [
    "UNMAPPED_ABBREVIATION",
    "UNMAPPED_LANGUAGE_GAP",
    "UNMAPPED_NONSTANDARD_TERM",
    "UNMAPPED_ONTOLOGY_GAP",
    "UNMAPPED_UNSUPPORTED_ENTITY_TYPE",
    "classify_unmapped_reason",
]
