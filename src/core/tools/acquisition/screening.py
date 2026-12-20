"""Screen acquired literature with the variant-case DORA MCP classifier.

The screening decision replaces the LLM relevance gate when enabled. A PDF is
accepted only when every configured head is positive. Screening failures are
fail-open: the document is kept and the caller records a warning, because a
classifier outage must not silently reduce the evidence corpus.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import pymupdf
from loguru import logger

from src.core.adapters.mcp.server import McpToolError
from src.core.adapters.mcp.variant_case import (
    DocumentScreening,
    McpVariantCaseClient,
    ScreeningRequest,
)
from src.core.config import Settings

_CJK_START = 0x3400
_CJK_END = 0x9FFF
_MAX_DOCUMENTS_PER_CALL = 64


@dataclass(frozen=True)
class ScreeningInput:
    """One acquired PDF to classify."""

    doc_id: str
    path: str
    title: str = ""
    abstract: str = ""
    language: str = ""


@dataclass(frozen=True)
class ScreeningBatch:
    """Aggregate screening result for one acquisition call."""

    decisions: dict[str, DocumentScreening] = field(default_factory=dict)
    accepted: frozenset[str] = frozenset()
    warnings: tuple[str, ...] = ()
    error: str | None = None


def screening_enabled(cfg: Settings) -> bool:
    """Return True when the MCP classifier is configured and screening is on."""
    return cfg.screening.enabled and cfg.mcp.variant_case.enabled


def accepts(decision: DocumentScreening, cfg: Settings) -> bool:
    """Return True when every required head voted positive."""
    if cfg.screening.require_case and decision.case.decision != "case":
        return False
    if cfg.screening.require_variant and decision.variant.decision != "variant":
        return False
    return True


def extract_text(path: str, *, max_pages: int, max_chars: int) -> str:
    """Extract bounded plain text from the first pages of a PDF."""
    try:
        doc = pymupdf.open(path)
    except Exception:
        return ""
    chunks: list[str] = []
    try:
        for index in range(min(max_pages, len(doc))):
            text = doc[index].get_text("text") or ""
            if text:
                chunks.append(text)
            if sum(len(chunk) for chunk in chunks) >= max_chars:
                break
    finally:
        doc.close()
    return "\n".join(chunks)[:max_chars]


def detect_language(text: str, fallback: str = "") -> str:
    """Use the configured language, else flag clearly Chinese text.

    The classifier only needs ``zh`` to pick its Chinese thresholds; other
    languages use the multilingual deployment thresholds.
    """
    language = (fallback or "").strip().lower()
    if language and language not in ("auto", "unknown"):
        return language
    cjk = sum(1 for char in text if _CJK_START <= ord(char) <= _CJK_END)
    visible = sum(1 for char in text if not char.isspace())
    return "zh" if visible and cjk / visible >= 0.2 else "en"


async def screen_documents(cfg: Settings, inputs: Sequence[ScreeningInput]) -> ScreeningBatch:
    """Classify inputs through the MCP service and decide acceptance.

    Empty or unreadable documents are accepted with a warning so scanned PDFs
    are not dropped by an extraction failure. An MCP failure accepts everything
    and returns ``error``.
    """
    if not screening_enabled(cfg) or not inputs:
        return ScreeningBatch(accepted=frozenset(item.doc_id for item in inputs))

    requests: list[ScreeningRequest] = []
    warnings: list[str] = []
    for item in inputs:
        text = extract_text(item.path, max_pages=cfg.screening.max_pages, max_chars=cfg.screening.max_chars)
        if not text.strip():
            warnings.append(f"screening_text_unavailable: {Path(item.path).name}")
            continue
        requests.append(
            ScreeningRequest(
                doc_id=item.doc_id,
                title=item.title,
                abstract=item.abstract,
                text=text,
                language=detect_language(text, item.language),
            )
        )

    requested_ids = {request.doc_id for request in requests}
    accepted = {item.doc_id for item in inputs if item.doc_id not in requested_ids}
    if not requests:
        return ScreeningBatch(accepted=frozenset(accepted), warnings=tuple(warnings))

    try:
        client = McpVariantCaseClient(cfg)
        decisions_list = []
        for start in range(0, len(requests), _MAX_DOCUMENTS_PER_CALL):
            decisions_list.extend(
                await client.classify(requests[start : start + _MAX_DOCUMENTS_PER_CALL])
            )
        decisions = tuple(decisions_list)
    except (McpToolError, OSError, ValueError) as exc:
        logger.warning("variant-case screening unavailable, keeping documents: {}", exc)
        return ScreeningBatch(
            accepted=frozenset(item.doc_id for item in inputs),
            warnings=tuple(warnings),
            error=str(exc),
        )

    by_id = {decision.doc_id: decision for decision in decisions}
    for request in requests:
        decision = by_id.get(request.doc_id)
        if decision is None:
            warnings.append(f"screening_result_missing: {request.doc_id}")
            accepted.add(request.doc_id)
            continue
        if accepts(decision, cfg):
            accepted.add(request.doc_id)
        else:
            logger.debug(
                "variant-case screening rejected {}: case={} variant={}",
                request.doc_id,
                decision.case.decision,
                decision.variant.decision,
            )

    return ScreeningBatch(
        decisions=by_id,
        accepted=frozenset(accepted),
        warnings=tuple(warnings),
    )


def screening_detail(decision: DocumentScreening) -> str:
    """Compact, non-sensitive audit detail for one decision."""
    return (
        f"case={decision.case.decision}:{decision.case.score:.3f}"
        f";variant={decision.variant.decision}:{decision.variant.score:.3f}"
    )
