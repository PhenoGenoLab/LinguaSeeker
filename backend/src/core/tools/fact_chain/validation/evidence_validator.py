"""Evidence validation: quote in source, value in quote, sane offsets.

Rules can produce offsets that drifted (NFKC folding, HTML entities, OCR line
joins). This module rejects such a candidate *before* it reaches the fact
contract, so a rejection names the evidence problem instead of an opaque
contract error.
"""

from __future__ import annotations

from src.core.shared.tools.fact_chain.contracts import DocumentWindow, SourceDocument
from src.core.shared.tools.fact_chain.core import comparison_needle, locate_quote


def validate_evidence(
    candidate: dict[str, object],
    *,
    document: SourceDocument,
    window: DocumentWindow,
) -> tuple[str, ...]:
    """Return every evidence problem for one candidate, empty when consistent."""
    quote = candidate.get("quote")
    raw_value = candidate.get("raw_value")
    if not isinstance(quote, str) or not quote.strip():
        return ("quote_missing",)
    if not isinstance(raw_value, str) or not raw_value.strip():
        return ("value_missing",)
    problems: list[str] = []
    try:
        local_start, local_end = locate_quote(window.text, quote)
    except ValueError:
        return ("quote_not_in_source",)
    start = window.start_offset + local_start
    end = window.start_offset + local_end
    if comparison_needle(raw_value) not in comparison_needle(quote):
        problems.append("value_not_in_quote")
    if end <= start:
        problems.append("empty_span")
    return tuple(problems)


def validate_span(candidate: dict[str, object], *, window_length: int) -> tuple[str, ...]:
    """Check a rule candidate's window-local span, when it carries one."""
    span = candidate.get("span")
    if not isinstance(span, tuple) or len(span) != 2:
        return ()
    start, end = span
    if not isinstance(start, int) or not isinstance(end, int):
        return ("invalid_span",)
    if start < 0 or end > window_length or end <= start:
        return ("span_out_of_bounds",)
    return ()


__all__ = ["validate_evidence", "validate_span"]
