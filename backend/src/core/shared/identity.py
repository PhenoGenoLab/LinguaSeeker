"""Canonical labels used when grouping evidence into variant rows.

These helpers are deliberately conservative: they normalize labels and common
notation drift without requiring an external gene-alias or HGVS service. The
first consumer is projection, so new evidence groups share one identity before
they are persisted.
"""

from __future__ import annotations

import re
import unicodedata

_UNKNOWN_VALUES = {
    "",
    "-",
    "—",
    "na",
    "n/a",
    "none",
    "null",
    "not specified",
    "unknown",
    "未知",
    "未提及",
}
_GENE_SUFFIX_RE = re.compile(r"\s*(?:基因|gene|\(gene\))\s*$", re.IGNORECASE)
_GENE_PREFIX_RE = re.compile(r"^\s*(?:gene|基因)\s*[:：]\s*", re.IGNORECASE)
_TRANSCRIPT_PREFIX_RE = re.compile(
    r"^(?:NM|NR|XM|XR|NG)_[\d.]+(?:\([^)]+\))?:",
    re.IGNORECASE,
)
_SPACE_RE = re.compile(r"\s+")
_DNA_PREFIXES = ("c.", "g.", "m.", "n.", "r.")


def _normalize_text(value: object) -> str:
    return _SPACE_RE.sub(" ", unicodedata.normalize("NFKC", str(value or "")).strip())


def is_unknown_value(value: object) -> bool:
    """Return whether a label is empty or an explicit unknown placeholder."""
    return _normalize_text(value).casefold() in _UNKNOWN_VALUES


def canonicalize_gene(value: object) -> str:
    """Return a stable gene label for grouping.

    Handles label suffixes (``GLA基因``/``GLA gene``), ``gene:`` prefixes,
    Unicode width, case, and unknown placeholders. It does not claim to resolve
    HGNC synonyms; that requires the standardization layer.
    """
    text = _normalize_text(value)
    text = _GENE_PREFIX_RE.sub("", text)
    previous = None
    while text != previous:
        previous = text
        text = _GENE_SUFFIX_RE.sub("", text).strip()
    if not text or is_unknown_value(text):
        return ""
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", text):
        return text.upper()
    return text


def _canonicalize_variant_site(value: str) -> str:
    text = _TRANSCRIPT_PREFIX_RE.sub("", _normalize_text(value))
    if not text or is_unknown_value(text):
        return ""
    if text.casefold().startswith(_DNA_PREFIXES):
        # Keep allele/effect case for display, but make the prefix and spacing
        # stable so ``c.92C > A`` and ``c.92C>A`` group together.
        prefix = text[:2].lower()
        return prefix + _SPACE_RE.sub("", text[2:])
    return text


def canonicalize_variant(value: object) -> str:
    """Return a stable variant label for grouping.

    Splits multi-site values on ``;`` and preserves their display order.
    Transcript prefixes and whitespace are removed and the DNA prefix is
    lowercased. Protein three-letter notation is left intact because converting
    it requires the full HGVS alias table.
    """
    text = _normalize_text(value)
    if not text or is_unknown_value(text):
        return ""
    if ";" in text:
        sites = [_canonicalize_variant_site(site) for site in text.split(";")]
        return "; ".join(site for site in sites if site)
    return _canonicalize_variant_site(text)
