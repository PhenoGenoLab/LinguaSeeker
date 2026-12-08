"""AgentScope-backed text client for benchmark and dataset scripts.

Benchmark code only needs "send a prompt, get text back". The pipeline's
AgentScope model factory already owns key rotation and retries, so this module
wraps it in the two shapes the scripts use: a list of chat models for
multi-provider failover, and one model for a single-call baseline.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from src.pipeline.runtime.agentscope_llm import create_chat_model
from src.pipeline.runtime.llm import ainvoke_model_text


def create_text_client(
    *,
    model: str,
    base_url: str,
    api_keys: Sequence[str],
    temperature: float = 0.0,
    max_tokens: int = 8192,
    timeout: float = 180,
) -> Any:
    """Build one AgentScope chat model from explicit connection settings."""
    return create_chat_model(
        model=model,
        base_url=base_url,
        api_keys=list(api_keys),
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )


async def ainvoke_text(client: Any, prompt: str, **kwargs: Any) -> str:
    """Send one prompt to an AgentScope model and return its text."""
    return await ainvoke_model_text(client, prompt, **kwargs)


async def ainvoke_with_failover(clients: Sequence[Any], messages: Any) -> str:
    """Call providers in order until one answers, then return its text.

    ``messages`` keeps the call sites readable: the first element is the system
    prompt and the second the user content, matching the old two-message form.
    """
    system_prompt, content = messages
    errors: list[str] = []
    for client in clients:
        try:
            response = await client([_system_msg(system_prompt), _user_msg(content)])
            return _text_of(response)
        except Exception as exc:  # noqa: BLE001 - the caller reports every provider failure
            errors.append(f"{type(exc).__name__}: {exc}")
    raise RuntimeError("all providers failed: " + "; ".join(errors))


def _system_msg(text: str) -> Any:
    from agentscope.message import SystemMsg

    return SystemMsg(name="system", content=text)


def _user_msg(text: str) -> Any:
    from agentscope.message import UserMsg

    return UserMsg(name="user", content=text)


def _text_of(response: Any) -> str:
    from agentscope.message import TextBlock

    blocks = getattr(response, "content", None) or []
    return "".join(block.text for block in blocks if isinstance(block, TextBlock)).strip()


__all__ = ["ainvoke_text", "ainvoke_with_failover", "create_text_client"]
