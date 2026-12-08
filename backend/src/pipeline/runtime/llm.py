"""Provider boundary for the source fact chain.

The chain only sees a ``Provider`` protocol, so tests inject local stubs and no
model name or network endpoint is hard-coded in the orchestration. Every stage's
default provider is an AgentScope skill (extract/verify/translate); this module
keeps the protocol, the transport error type and the text bridge those skills
and the remaining non-agent callers share.
"""

from __future__ import annotations

from typing import Any, Protocol

from src.pipeline.runtime.agent import run_coroutine_sync


class ProviderError(Exception):
    """A provider call failed (transport, refusal, empty content or quota)."""


class Provider(Protocol):
    """Minimal synchronous text-in/text-out model interface."""

    def invoke(self, *, stage: str, model_id: str, prompt: str, payload: str) -> str: ...


async def ainvoke_model_text(model: Any, content: str, **kwargs: Any) -> str:
    """Call an AgentScope chat model and return its text blocks joined."""
    from agentscope.message import TextBlock, UserMsg

    response = await model([UserMsg(name="user", content=content)], **kwargs)
    blocks = getattr(response, "content", None) or []
    text = "".join(block.text for block in blocks if isinstance(block, TextBlock)).strip()
    if not text:
        raise ProviderError("empty model reply")
    return text


def invoke_model_text(model: Any, content: str, **kwargs: Any) -> str:
    """Synchronous wrapper around :func:`ainvoke_model_text`."""
    return run_coroutine_sync(lambda: ainvoke_model_text(model, content, **kwargs))


__all__ = ["Provider", "ProviderError", "ainvoke_model_text", "invoke_model_text"]
