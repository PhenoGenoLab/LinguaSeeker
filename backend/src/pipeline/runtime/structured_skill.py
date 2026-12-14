"""Bounded AgentScope skill: one prompt, one structured reply, no free planning."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from loguru import logger
from pydantic import BaseModel, ValidationError

from src.core.shared.contracts.skill_io import SkillError, SkillFailureKind, SkillRequest, SkillResult
from src.core.shared.tools.fact_chain.contracts import ChainContractError, canonical_json
from src.core.shared.tools.fact_chain.core import validate_reply_schema
from src.pipeline.runtime.llm import ProviderError


class StructuredStageSkill:
    """One fact-chain stage whose model call is an AgentScope agent."""

    name: str
    stage: str
    skill_directory: str
    """Directory holding this stage's SKILL.md card."""
    reply_schema: type[BaseModel]
    system_prompt: str
    default_tier: str

    def __init__(
        self,
        cfg: Any,
        *,
        tier: str | None = None,
        model: Any | None = None,
        agent_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._cfg = cfg
        self._tier = tier or self.default_tier
        self._model = model
        self._agent_factory = agent_factory

    def _build_agent(self) -> Any:
        if self._agent_factory is not None:
            return self._agent_factory()
        from agentscope.agent import Agent

        if self._model is None:
            from src.pipeline.runtime.agentscope_llm import build_chat_model

            self._model = build_chat_model(self._cfg, tier=self._tier)
        from agentscope.tool import Toolkit

        from src.pipeline.runtime.stage_agent import bounded_react_config, unattended_state

        return Agent(
            name=self.name,
            system_prompt=self.system_prompt,
            model=self._model,
            react_config=bounded_react_config(),
            state=unattended_state(),
            toolkit=Toolkit(skills_or_loaders=[self.skill_directory]),
        )

    def call(self, request: SkillRequest) -> SkillResult:
        """Run one stage request and return its validated structured reply."""
        if request.stage != self.stage:
            raise SkillError(
                f"{self.stage} skill received stage={request.stage}",
                kind=SkillFailureKind.PERMANENT,
            )
        started = time.perf_counter()
        try:
            from src.pipeline.runtime.agent import extract_usage, load_structured, run_reply_sync

            message = run_reply_sync(self._build_agent(), request.payload, self.reply_schema)
            data = load_structured(message, self.reply_schema)
            validate_reply_schema(data, self.stage)
            in_tok, out_tok, cache_tok = extract_usage(message)
        except SkillError:
            raise
        except (ValidationError, ValueError, ChainContractError) as exc:
            raise SkillError(f"{self.stage}: schema failure: {exc}") from exc
        except Exception as exc:  # noqa: BLE001 - the runner classifies and retries
            raise SkillError(f"{self.stage}: agent failure: {exc}") from exc
        return SkillResult(
            stage=request.stage,
            data=data,
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
            input_tokens=in_tok,
            output_tokens=out_tok,
            cache_input_tokens=cache_tok,
        )

    def invoke(self, *, stage: str, model_id: str, prompt: str, payload: str) -> str:
        """Provider-protocol adapter. Skill failures are provider failures the runner retries."""
        request = SkillRequest(stage=stage, model_id=model_id, window_id="", prompt=prompt, payload=payload)
        try:
            result = self.call(request)
        except SkillError as exc:
            raise ProviderError(str(exc)) from exc
        logger.debug(
            "fact chain {} agent ok: model={}, latency_ms={}, input_tokens={}, output_tokens={}, cache_input_tokens={}",
            self.stage,
            model_id,
            result.latency_ms,
            result.input_tokens,
            result.output_tokens,
            result.cache_input_tokens,
        )
        return canonical_json(result.data)


__all__ = ["StructuredStageSkill"]
