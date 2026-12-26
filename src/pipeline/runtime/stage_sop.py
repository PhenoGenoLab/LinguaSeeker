"""AgentScope SOP runners used inside one pipeline stage.

The outer pipeline is a LangGraph. A stage does not build a second graph and
does not retry by calling its own tool after the agent skips it. Milestone
order and tool-call acceptance are an AgentScope SOP.
"""

from __future__ import annotations

import inspect
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any

from agentscope.message import UserMsg
from agentscope.sop import SOP, SOPEngine, SOPPhase, SOPStepBase, SOPStepRunState
from loguru import logger


class StageAbort(Exception):
    """A milestone aborted the stage; the error propagates to the caller.

    Different from ``StageStop``: a stop is an accepted early finish, an abort is
    a failure the stage must report (budget exhaustion, a cancelled run).
    """


class StageStop(Exception):
    """A milestone ended the stage on purpose. Later milestones do not run."""


class BoundToolError(RuntimeError):
    """The stage agent ended without calling the tool that owns the result."""


class CallStep(SOPStepBase):
    """One milestone whose work is a callable, accepted when the callable returns."""

    def __init__(
        self,
        subject: str,
        description: str,
        action: Callable[[], Awaitable[None] | None],
        *,
        max_attempts: int = 1,
    ) -> None:
        super().__init__(subject, description, max_attempts)
        self._action = action

    async def reply_stream(
        self,
        inputs: Any,
        state: SOPStepRunState,
    ) -> AsyncGenerator[Any, None]:
        del inputs
        try:
            result = self._action()
            if inspect.isawaitable(result):
                await result
        except StageStop:
            self.record(state, True, verifier=self.subject)
            state.phase = SOPPhase.COMPLETED
            raise
        except StageAbort as exc:
            self.record(state, False, str(exc), verifier=self.subject)
            state.phase = SOPPhase.FAILED
            raise
        except Exception as exc:
            self.record(state, False, str(exc), verifier=self.subject)
            state.phase = SOPPhase.FAILED
            return

        self.record(state, True, verifier=self.subject)
        if False:
            yield None


class _BoundToolStep(SOPStepBase):
    """Ask the agent to call one tool; a missing result is a refused attempt."""

    def __init__(
        self,
        *,
        name: str,
        instruction: str,
        refusal: str,
        agent: Any,
        holder: dict[str, Any],
        max_attempts: int,
    ) -> None:
        super().__init__(name, instruction, max_attempts)
        self._instruction = instruction
        self._refusal = refusal
        self._agent = agent
        self._holder = holder

    async def reply_stream(
        self,
        inputs: Any,
        state: SOPStepRunState,
    ) -> Any:
        content = self._refusal if state.verifications else self._instruction
        await self._agent.reply(UserMsg(name="user", content=content))
        if "result" in self._holder:
            self.record(state, True, verifier=self.subject)
        else:
            self.record(state, False, self._refusal, verifier=self.subject)
        if False:
            yield None


async def run_sop(
    steps: list[SOPStepBase],
    *,
    name: str,
    description: str,
    content: str,
) -> SOPEngine:
    """Run one stage SOP and return the engine that walked it."""
    engine = SOPEngine(SOP(name=name, steps=steps, description=description))
    try:
        async for _event in engine.reply_stream(UserMsg(name="user", content=content)):
            pass
    except StageStop:
        return engine
    return engine


def _build_tool_agent(
    *,
    name: str,
    system_prompt: str,
    cfg: Any,
    tool: Callable[..., Awaitable[str]],
    skill_dir: str,
    allow_message: str,
    max_retries: int,
) -> Any:
    from agentscope.agent import Agent, ModelConfig
    from agentscope.tool import Toolkit

    from src.pipeline.runtime.agentscope_llm import build_chat_model
    from src.pipeline.runtime.stage_agent import allowed_tool, bounded_react_config, unattended_state

    return Agent(
        name=name,
        system_prompt=system_prompt,
        model=build_chat_model(cfg, tier="fast", thinking_enable=False),
        model_config=ModelConfig(max_retries=max_retries),
        react_config=bounded_react_config(),
        state=unattended_state(),
        toolkit=Toolkit(
            tools=[allowed_tool(tool, allow_message)],
            skills_or_loaders=[str(skill_dir)],
        ),
    )


async def run_bound_tool(
    *,
    name: str,
    system_prompt: str,
    instruction: str,
    refusal: str,
    tool: Callable[..., Awaitable[str]],
    skill_dir: str,
    cfg: Any,
    agent: Any | None,
    holder: dict[str, Any],
    allow_message: str,
    max_retries: int,
    max_attempts: int = 2,
) -> None:
    """Run the stage agent until its tool stores a result, or fail the stage.

    There is no direct tool call after the agent gives up. The tool is the
    agent's only way to produce ``holder['result']``.
    """
    worker = (
        agent
        if agent is not None
        else _build_tool_agent(
            name=name,
            system_prompt=system_prompt,
            cfg=cfg,
            tool=tool,
            skill_dir=skill_dir,
            allow_message=allow_message,
            max_retries=max_retries,
        )
    )
    engine = await run_sop(
        [
            _BoundToolStep(
                name=name,
                instruction=instruction,
                refusal=refusal,
                agent=worker,
                holder=holder,
                max_attempts=max_attempts,
            )
        ],
        name=name,
        description=system_prompt,
        content=instruction,
    )
    if engine.phase is not SOPPhase.COMPLETED or "result" not in holder:
        logger.warning("{}: agent did not call its tool", name)
        raise BoundToolError(f"{name}: agent did not call its tool")


__all__ = ["BoundToolError", "CallStep", "StageAbort", "StageStop", "run_bound_tool", "run_sop"]
