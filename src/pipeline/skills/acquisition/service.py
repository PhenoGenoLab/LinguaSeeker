"""Phase 1 skill: document acquisition.

The agent is the only path. It must call the `acquire_document` tool, whose
result is the real ``DocumentAcquisitionResult`` (no JSON round-trip, so
dataclass fields, enums and nested entries survive intact). If the agent does
not call the tool, the stage fails; a tool that raises still fails the phase.

The instruction text lives in this directory's ``SKILL.md``, which AgentScope
registers on the agent toolkit.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from src.core.tools.acquisition.contracts import AcquisitionSource, DocumentAcquisitionRequest
from src.core.tools.acquisition.core import parse_identifier


class AcquisitionSkill:
    """Bounded agent for Phase 1: one tool, one request, one result."""

    name = "acquisition"

    def __init__(self, cfg: Any = None, service: Any = None, agent: Any = None) -> None:
        self._cfg = cfg
        self._service = service
        self._agent = agent
        self._tool: Callable[[str], Awaitable[str]] | None = None

    @property
    def service(self) -> Any:
        if self._service is None:
            from src.core.tools.acquisition.service import DocumentAcquisitionService

            self._service = DocumentAcquisitionService()
        return self._service

    async def acquire(self, request: Any) -> Any:
        """Acquire one document through the agent's single tool."""
        if (
            isinstance(request, DocumentAcquisitionRequest)
            and request.source == AcquisitionSource.ONLINE
            and (request.identifiers or parse_identifier(request.query or ""))
        ):
            return await self.service.acquire(request)
        holder: dict[str, Any] = {}

        async def acquire_document(payload: str) -> str:
            """Acquire the bound request and return a short status string."""
            holder["result"] = await self.service.acquire(request)
            return "acquired"

        self._tool = acquire_document
        from src.pipeline.runtime.skill_card import instruction
        from src.pipeline.runtime.stage_sop import run_bound_tool

        root = Path(__file__).resolve().parent
        await run_bound_tool(
            name=self.name,
            system_prompt=instruction(Path(__file__).resolve().parent),
            instruction="acquire the document",
            refusal="You must call the `acquire_document` tool now; do not answer in text.",
            tool=acquire_document,
            skill_dir=root,
            cfg=self._cfg,
            agent=self._agent,
            holder=holder,
            allow_message="acquisition tool is always allowed in this pipeline",
            max_retries=0,
        )
        return holder["result"]


__all__ = ["AcquisitionSkill"]
