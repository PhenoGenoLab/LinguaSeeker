"""Phase 4 skill: entity standardization and knowledge alignment.

Same contract as acquisition/parsing: the agent must call the
`standardize_entities` tool, whose real ``StandardizationResult`` is returned
unchanged. A skipped tool fails the stage. Persistence and transaction scope
belong to the injected runner. The instruction text lives in this directory's
``SKILL.md``.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any


class StandardizationSkill:
    """Bounded agent for Phase 4: one tool that standardizes a dual result."""

    name = "standardization"

    def __init__(self, cfg: Any = None, runner: Any = None, agent: Any = None) -> None:
        self._cfg = cfg
        self._runner = runner
        self._agent = agent
        self._tool: Callable[[str], Awaitable[str]] | None = None

    async def run_dual_result(
        self,
        dual_result: Any,
        *,
        source_document_id: str | None = None,
        processing_run_id: str | None = None,
        owner_user_id: str | None = None,
    ) -> Any:
        """Standardize one dual-extraction result through the agent's tool."""
        if self._runner is None:
            raise RuntimeError(f"{self.name}: standardization runner is not configured")
        holder: dict[str, Any] = {}

        async def standardize_entities(payload: str) -> str:
            """Standardize the bound result; call with payload='standardize'."""
            holder["result"] = await self._runner.run_dual_result(
                dual_result,
                source_document_id=source_document_id,
                processing_run_id=processing_run_id,
                owner_user_id=owner_user_id,
            )
            return "standardized"

        self._tool = standardize_entities
        from src.pipeline.runtime.skill_card import instruction
        from src.pipeline.runtime.stage_sop import run_bound_tool

        await run_bound_tool(
            name=self.name,
            system_prompt=instruction(Path(__file__).resolve().parent),
            instruction="Call standardize_entities(payload='standardize') now; the result is already bound.",
            refusal="You must call the `standardize_entities` tool now; do not answer in text.",
            tool=standardize_entities,
            skill_dir=Path(__file__).resolve().parent,
            cfg=self._cfg,
            agent=self._agent,
            holder=holder,
            allow_message="standardization tool is always allowed in this pipeline",
            max_retries=3,
        )
        return holder["result"]


__all__ = ["StandardizationSkill"]
