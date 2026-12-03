"""Check the current deployment's acquisition model without submitting a run.

Run `make acquisition-model-check` with the same environment and config layers
as the backend worker. This sends a short prompt, not literature or user data.
"""

from __future__ import annotations

import asyncio

import openai
from agentscope.message import UserMsg
from loguru import logger

from src.core.config import get_config
from src.pipeline.skills.runtime.agentscope_llm import build_chat_model


async def main() -> int:
    """Return a nonzero exit status if the configured model cannot respond."""
    try:
        model = build_chat_model(get_config(), tier="fast")
        await model(messages=[UserMsg(name="operator", content="Reply with OK.")], max_completion_tokens=64)
    except openai.APIStatusError as exc:
        logger.error(
            "Acquisition model check failed: provider_status={}, provider_code={}, request_id={}",
            exc.status_code,
            exc.code,
            exc.request_id,
        )
        return 1
    except (openai.OpenAIError, ValueError) as exc:
        logger.error("Acquisition model check failed: {}", type(exc).__name__)
        return 1
    logger.info("Acquisition model check passed: {}", model.model)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
