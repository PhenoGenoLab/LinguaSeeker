"""Sync bridge for AgentScope's asynchronous ``Agent.reply``.

AgentScope is async-only; the fact-chain runner is synchronous and already runs
in a worker thread (``asyncio.to_thread``). This module keeps that single bridge
in one place. Agent construction, toolkits and message objects come straight
from AgentScope - nothing is re-implemented here.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypeVar

from agentscope.agent import Agent
from agentscope.message import Msg, UserMsg
from pydantic import BaseModel

T = TypeVar("T")


def run_coroutine_sync(factory: Callable[[], Coroutine[object, object, T]]) -> T:
    """Run an AgentScope coroutine from synchronous code."""

    def _run() -> T:
        return asyncio.run(factory())

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return _run()
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(_run).result()


def run_reply_sync(agent: Agent, content: str, schema: type[BaseModel]) -> Msg:
    """Return ``agent.reply(..., structured_schema=schema)`` from sync code.

    The runner normally has no running loop, so ``asyncio.run`` is enough.
    When a loop is already active (direct reuse from async callers), the call
    runs in a dedicated thread instead of failing on a nested loop.
    """

    return run_coroutine_sync(
        lambda: agent.reply(
            UserMsg(name="user", content=content),
            structured_schema=schema,
        )
    )


def load_structured(message: Msg, schema: type[BaseModel]) -> dict[str, Any]:
    """Return the agent's structured object, or the first JSON object in its text."""
    structured = getattr(message, "structured_output", None)
    if not isinstance(structured, dict):
        text = message.get_text_content() if hasattr(message, "get_text_content") else str(message.content)
        start = text.find("{")
        if start < 0:
            raise ValueError("agent returned no structured output")
        try:
            structured, _ = json.JSONDecoder().raw_decode(text[start:])
        except json.JSONDecodeError as exc:
            raise ValueError(f"structured output is not JSON: {exc}") from exc
    if not isinstance(structured, dict):
        raise ValueError("structured output is not an object")
    return schema.model_validate(structured).model_dump()


def extract_usage(message: Any) -> tuple[int, int, int]:
    """Return ``(input_tokens, output_tokens, cache_input_tokens)`` from an AgentScope reply."""
    usage = getattr(message, "usage", None)
    if usage is None:
        return 0, 0, 0
    return (
        int(getattr(usage, "input_tokens", 0) or 0),
        int(getattr(usage, "output_tokens", 0) or 0),
        int(getattr(usage, "cache_input_tokens", 0) or 0),
    )


__all__ = ["extract_usage", "load_structured", "run_coroutine_sync", "run_reply_sync"]
