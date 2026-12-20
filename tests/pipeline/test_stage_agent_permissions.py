"""Pipeline agents must never park waiting for a person to approve a tool."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from agentscope.credential import CredentialBase
from agentscope.formatter import OpenAIChatFormatter
from agentscope.message import TextBlock, ToolCallBlock, UserMsg
from agentscope.model import ChatModelBase, ChatResponse
from agentscope.permission import PermissionMode

from src.pipeline.runtime.stage_agent import unattended_state
from src.pipeline.skills.extraction.extract import ExtractSkill


class _Credential(CredentialBase):
    @classmethod
    def get_chat_model_class(cls):
        return _Model


class _Model(ChatModelBase):
    """Calls the read-only window helper on turn one, then answers."""

    def __init__(self) -> None:
        super().__init__(credential=_Credential(), model="fake", parameters=None, stream=False)
        self.formatter = OpenAIChatFormatter()
        self.turns = 0

    async def _call_api(self, model_name, messages, tools=None, tool_choice=None, **kwargs):  # noqa: ANN001
        self.turns += 1
        if self.turns == 1:
            return ChatResponse(
                content=[ToolCallBlock(id="c1", name="quote_in_window", input='{"quote": "severe hypotonia"}')],
                is_last=True,
            )
        return ChatResponse(content=[TextBlock(text="done")], is_last=True)


def test_unattended_state_denies_instead_of_asking() -> None:
    assert unattended_state().permission_context.mode is PermissionMode.DONT_ASK


@pytest.mark.asyncio
async def test_extract_agent_completes_when_it_calls_the_window_helper() -> None:
    """A tool without an explicit allow would otherwise park the reply."""
    skill = ExtractSkill(SimpleNamespace(), model=_Model())
    agent = skill._build_agent("The patient had severe hypotonia.")

    message = await agent.reply(UserMsg(name="user", content="extract"))

    assert message.finished_reason == "completed"
    assert agent.state.permission_context.mode is PermissionMode.DONT_ASK


def test_abort_escapes_the_sop_instead_of_being_recorded_as_a_failed_step() -> None:
    """Budget exhaustion must reach the caller, not look like a refused milestone."""
    import asyncio

    from src.pipeline.runtime.stage_sop import CallStep, StageAbort, run_sop

    def abort() -> None:
        raise StageAbort("budget gone")

    try:
        asyncio.run(run_sop([CallStep("extract", "d", abort)], name="n", description="d", content="c"))
    except StageAbort as exc:
        assert str(exc) == "budget gone"
    else:
        raise AssertionError("StageAbort was swallowed by the SOP engine")


def test_stage_agents_use_a_bounded_react_budget() -> None:
    """Default 50 iterations × 2 SOP attempts is unbounded in practice."""
    from unittest.mock import patch

    import src.pipeline.runtime.agentscope_llm as llm
    from src.pipeline.runtime.stage_agent import bounded_react_config
    from src.pipeline.runtime.stage_sop import _build_tool_agent

    def tool(payload: str) -> str:
        """Do it."""
        return "ok"

    assert bounded_react_config().max_iters == 8
    with patch.object(llm, "build_chat_model", return_value=object()):
        agent = _build_tool_agent(
            name="acquisition",
            system_prompt="s",
            cfg=object(),
            tool=tool,
            skill_dir="src/pipeline/skills/acquisition",
            allow_message="ok",
            max_retries=0,
        )
    assert agent.react_config.max_iters == 8
