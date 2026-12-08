"""Benchmark LLM helpers go through the AgentScope runtime, not LangChain."""

from __future__ import annotations

from typing import Any

import pytest
from agentscope.message import TextBlock
from agentscope.model import ChatResponse

from src.pipeline.runtime.benchmark_llm import ainvoke_text, ainvoke_with_failover, create_text_client


class _Model:
    """Records the messages it received and answers with one text block."""

    def __init__(self, reply: str | Exception) -> None:
        self.reply = reply
        self.messages: list[list[Any]] = []

    async def __call__(self, messages: list[Any]) -> ChatResponse:
        self.messages.append(messages)
        if isinstance(self.reply, Exception):
            raise self.reply
        return ChatResponse(content=[TextBlock(text=self.reply)], is_last=True)


@pytest.mark.asyncio
async def test_ainvoke_text_returns_the_model_text() -> None:
    model = _Model("part1")

    assert await ainvoke_text(model, "prompt") == "part1"


@pytest.mark.asyncio
async def test_ainvoke_with_failover_skips_a_failing_provider() -> None:
    failing = _Model(RuntimeError("provider down"))
    working = _Model("answer")

    result = await ainvoke_with_failover([failing, working], ("system", "user content"))

    assert result == "answer"
    assert len(failing.messages) == 1
    system_msg, user_msg = working.messages[0]
    assert system_msg.get_text_content() == "system"
    assert user_msg.get_text_content() == "user content"


@pytest.mark.asyncio
async def test_ainvoke_with_failover_reports_every_provider_failure() -> None:
    with pytest.raises(RuntimeError, match="all providers failed"):
        await ainvoke_with_failover([_Model(RuntimeError("a")), _Model(RuntimeError("b"))], ("s", "u"))


def test_create_text_client_requires_at_least_one_key() -> None:
    with pytest.raises(ValueError, match="no API key"):
        create_text_client(model="m", base_url="http://test", api_keys=["  "])
