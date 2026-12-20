"""Literature screening through the variant-case DORA MCP server.

Expected tool contract (JSON object):

    {"documents": [
        {"doc_id": "...",
         "case": {"score": 0.93, "decision": "case", "threshold": 0.877},
         "variant": {"score": 0.81, "decision": "variant", "threshold": 0.687},
         "final": "case_variant"}
    ]}

The model has two independent heads. ``case`` answers whether the document is
a case report / case series; ``variant`` answers whether it reports a concrete
genetic variant. Callers decide which heads are required.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from src.core.adapters.mcp.server import McpToolClient, McpToolError
from src.core.config import Settings


@dataclass(frozen=True)
class HeadVerdict:
    """One classification head's calibrated score and decision."""

    score: float
    decision: str
    threshold: float


@dataclass(frozen=True)
class DocumentScreening:
    """Screening result for one document."""

    doc_id: str
    case: HeadVerdict
    variant: HeadVerdict
    final: str = ""


@dataclass(frozen=True)
class ScreeningRequest:
    """One document to classify."""

    doc_id: str
    title: str = ""
    abstract: str = ""
    text: str = ""
    language: str = ""


class McpVariantCaseClient:
    """Thin adapter over the variant-case screening MCP server."""

    def __init__(self, cfg: Settings):
        self._client = McpToolClient(cfg.mcp.variant_case, name="variant_case")

    async def classify(self, documents: Sequence[ScreeningRequest]) -> tuple[DocumentScreening, ...]:
        """Classify documents and return one verdict per input document."""
        payload = await self._client.call(
            {
                "documents": [
                    {
                        "doc_id": document.doc_id,
                        "title": document.title,
                        "abstract": document.abstract,
                        "text": document.text,
                        "language": document.language,
                    }
                    for document in documents
                ]
            }
        )
        return _decode(payload)


def _decode(payload: dict[str, Any]) -> tuple[DocumentScreening, ...]:
    raw_documents = payload.get("documents")
    if not isinstance(raw_documents, list):
        raise McpToolError("variant_case MCP result 'documents' must be a list")

    results: list[DocumentScreening] = []
    for raw in raw_documents:
        if not isinstance(raw, dict):
            raise McpToolError("variant_case MCP result contains a non-object document")
        doc_id = str(raw.get("doc_id") or "").strip()
        if not doc_id:
            raise McpToolError("variant_case MCP document is missing 'doc_id'")
        results.append(
            DocumentScreening(
                doc_id=doc_id,
                case=_head(raw.get("case"), "case"),
                variant=_head(raw.get("variant"), "variant"),
                final=str(raw.get("final") or ""),
            )
        )
    return tuple(results)


def _head(raw: object, name: str) -> HeadVerdict:
    if not isinstance(raw, dict):
        raise McpToolError(f"variant_case MCP document is missing the '{name}' head")
    try:
        score = float(raw["score"])
        threshold = float(raw["threshold"])
    except (KeyError, TypeError, ValueError) as exc:
        raise McpToolError(f"variant_case MCP '{name}' head requires numeric score and threshold") from exc
    decision = str(raw.get("decision") or "").strip()
    if not decision:
        raise McpToolError(f"variant_case MCP '{name}' head is missing 'decision'")
    return HeadVerdict(score=score, decision=decision, threshold=threshold)
