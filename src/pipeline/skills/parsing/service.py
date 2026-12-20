"""Phase 2 skill: document parsing through the remote MinerU API.

Same contract as acquisition: the agent must call the `parse_document` tool and
the tool's real ``ParseResult`` is returned unchanged. A skipped tool fails the
stage. The instruction text lives in this directory's ``SKILL.md``.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any


class ParsingSkill:
    """Bounded agent for Phase 2: one tool that parses and saves artifacts."""

    name = "parsing"

    def __init__(self, cfg: Any = None, service: Any = None, agent: Any = None) -> None:
        self._cfg = cfg
        self._service = service
        self._agent = agent
        self._tool: Callable[[str], Awaitable[str]] | None = None

    @property
    def service(self) -> Any:
        if self._service is None:
            from src.core.tools.parsing import create_parse_service

            self._service = create_parse_service()
        return self._service

    async def parse_local_files_and_save(self, *, file_paths: list[str], output_dir: str) -> Any:
        """Parse the given files through the agent's single tool."""
        holder: dict[str, Any] = {}

        async def parse_document(payload: str) -> str:
            """Parse the bound files; call with payload='parse'."""
            holder["result"] = await self.service.parse_local_files_and_save(
                file_paths=file_paths, output_dir=output_dir
            )
            return "parsed"

        self._tool = parse_document
        from src.pipeline.runtime.skill_card import instruction
        from src.pipeline.runtime.stage_sop import run_bound_tool

        await run_bound_tool(
            name=self.name,
            system_prompt=instruction(Path(__file__).resolve().parent),
            instruction="Call parse_document(payload='parse') now; the files are already bound.",
            refusal="You must call the `parse_document` tool now; do not answer in text.",
            tool=parse_document,
            skill_dir=Path(__file__).resolve().parent,
            cfg=self._cfg,
            agent=self._agent,
            holder=holder,
            allow_message="parsing tool is always allowed in this pipeline",
            max_retries=3,
        )
        return holder["result"]


__all__ = ["ParsingSkill"]
