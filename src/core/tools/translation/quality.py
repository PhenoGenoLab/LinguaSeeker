"""Pure quality metrics for persisted full-document translations."""

from __future__ import annotations

import re
from typing import Any, Iterable

from src.core.tools.translation.contracts import TranslationQuality
from src.core.tools.translation.translate.language_detector import _CJK_RE

_WHITESPACE_RE = re.compile(r"\s+")
_TEXT_BLOCK_TYPES = {"text", "title"}


def _block_field(block: Any, name: str) -> Any:
    if isinstance(block, dict):
        return block.get(name)
    return getattr(block, name, None)


def _text_block_count(blocks: Iterable[Any] | None) -> int:
    """Count non-empty text/title blocks without counting images or tables."""
    count = 0
    for block in blocks or []:
        block_type = _block_field(block, "type")
        text = _block_field(block, "text")
        if block_type in _TEXT_BLOCK_TYPES and isinstance(text, str) and text.strip():
            count += 1
    return count


def compute_translation_quality(
    *,
    status: str,
    source_text: str,
    translated_text: str,
    source_blocks: Iterable[Any] | None = None,
    translated_blocks: Iterable[Any] | None = None,
    terminology_map: dict[str, str] | None = None,
    provider: str | None = None,
    model: str | None = None,
    duration_seconds: float | None = None,
    warnings: Iterable[str] | None = None,
    error: str | None = None,
) -> TranslationQuality:
    """Compute reader-facing translation quality from the persisted payload."""
    source_text = source_text or ""
    translated_text = translated_text or ""
    source_block_count = _text_block_count(source_blocks)
    translated_block_count = _text_block_count(translated_blocks)
    block_coverage = None
    if source_block_count:
        block_coverage = min(1.0, translated_block_count / source_block_count)

    compact_chars = len(_WHITESPACE_RE.sub("", translated_text))
    cjk_ratio = len(_CJK_RE.findall(translated_text)) / compact_chars if compact_chars else 0.0
    glossary = terminology_map or {}
    lower_translation = translated_text.lower()
    terminology_hits = sum(
        1
        for value in glossary.values()
        if isinstance(value, str) and value.strip() and value.lower() in lower_translation
    )
    warning_list = list(warnings or [])
    if block_coverage is not None and block_coverage < 0.6:
        warning_list.append(f"low_block_coverage: {block_coverage:.0%}")
    if cjk_ratio > 0.4:
        warning_list.append(f"source_language_residue: {cjk_ratio:.0%}")

    return TranslationQuality(
        status=status,
        provider=provider,
        model=model,
        duration_seconds=duration_seconds,
        source_chars=len(source_text),
        translated_chars=len(translated_text),
        block_coverage=block_coverage,
        untranslated_cjk_ratio=round(cjk_ratio, 4),
        redaction_count=translated_text.count("[REDACTED]"),
        terminology_size=len(glossary),
        terminology_hits=terminology_hits,
        warnings=warning_list,
        error=error,
    )
