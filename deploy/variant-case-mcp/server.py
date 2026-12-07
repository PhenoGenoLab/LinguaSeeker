"""MCP server: screen biomedical documents with lanshi/variant-case-dora.

Run (streamable HTTP):

    VARIANT_CASE_MODEL_DIR=/models/variant-case-dora \
    MCP_HOST=0.0.0.0 MCP_PORT=8010 python server.py

The single tool, ``classify_documents``, returns calibrated per-head scores and
decisions for each document. Callers keep a document only when both heads are
positive.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

from loguru import logger
from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, Field

from model import get_model

MAX_DOCUMENTS = int(os.environ.get("VARIANT_CASE_MAX_DOCUMENTS", "64"))

mcp = MCPServer(
    name="variant-case-dora",
    version="1.0.0",
    instructions=(
        "Classify biomedical documents with two independent heads: case report "
        "and concrete genetic variant. Keep a document only when both heads are positive."
    ),
)


class DocumentInput(BaseModel):
    """One document to classify."""

    doc_id: str = Field(description="Caller-provided identifier echoed in the result")
    title: str = ""
    abstract: str = ""
    text: str = Field(default="", description="Full text or a bounded excerpt")
    language: str = Field(
        default="",
        description="ISO 639-1 language; zh selects the Chinese deployment thresholds",
    )


@mcp.tool(
    name="classify_documents",
    description="Classify documents on case-report and genetic-variant heads.",
)
async def classify_documents(documents: list[DocumentInput]) -> dict[str, Any]:
    """Return calibrated head scores and decisions for every document."""
    if not documents:
        return {"model": "variant-case-dora", "documents": []}
    if len(documents) > MAX_DOCUMENTS:
        raise ValueError(f"at most {MAX_DOCUMENTS} documents per call")

    payload = [document.model_dump() for document in documents]
    model = await asyncio.to_thread(get_model)
    results = await asyncio.to_thread(model.predict, payload)
    logger.info("classified {} documents", len(results))
    return {
        "model": "lanshi/variant-case-dora",
        "thresholds": {
            "default": model.base_thresholds,
            "zh": model.zh_thresholds,
        },
        "documents": results,
    }


def main() -> None:
    host = os.environ.get("MCP_HOST", "0.0.0.0")
    port = int(os.environ.get("MCP_PORT", "8010"))
    logger.info("starting variant-case MCP server on {}:{}", host, port)
    mcp.run(transport="streamable-http", host=host, port=port)


if __name__ == "__main__":
    main()
