"""Tests for Phase 4 LLM providers."""

import json

import pytest
from src.pipeline.skills.review.providers import (
    ReasoningLLMProvider,
)


def test_reasoning_provider_uses_reasoning_config():
    """ReasoningLLMProvider reads base_url from reasoning config."""
    provider = ReasoningLLMProvider()
    # Should use cfg.reasoning.base_url (direct API)
    assert provider._base_url is not None


def test_reasoning_provider_timeout_from_nested_config():
    """ReasoningLLMProvider reads timeout from cfg.reasoning.timeout."""
    provider = ReasoningLLMProvider()
    assert isinstance(provider._timeout, int)
    assert provider._timeout > 0


@pytest.mark.asyncio
async def test_reasoning_llm_provider_reuses_httpx_client():
    """ReasoningLLMProvider should reuse a single httpx.AsyncClient across calls."""
    from unittest.mock import AsyncMock, MagicMock, patch

    with patch("src.pipeline.skills.review.providers.get_config") as mock_cfg:
        mock_cfg.return_value.reasoning = MagicMock(
            api_key="test-key",
            model="test-model",
            base_url="http://localhost:8001",
            timeout=30,
        )
        from src.pipeline.skills.review.providers import (
            ReasoningLLMProvider,
        )

        provider = ReasoningLLMProvider()

        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.json.return_value = {"choices": [{"message": {"content": "test"}}]}
        mock_response.raise_for_status = MagicMock()
        mock_client.post = AsyncMock(return_value=mock_response)
        mock_client.is_closed = False

        with patch("httpx.AsyncClient", return_value=mock_client):
            await provider.generate(system_prompt="test", user_message="test")
            await provider.generate(system_prompt="test", user_message="test")

            # httpx.AsyncClient should only be instantiated once
            import httpx

            assert httpx.AsyncClient.call_count == 1

        await provider.close()


@pytest.mark.asyncio
async def test_supervisor_uses_injected_provider():
    """Supervisor should use an injected provider, not create a new one per call."""
    from unittest.mock import AsyncMock, MagicMock, patch
    from src.pipeline.skills.review.chat_service import ChatService
    from src.pipeline.skills.review.supervisor import Supervisor

    mock_session = AsyncMock()
    mock_provider = MagicMock()
    mock_provider.generate = AsyncMock(return_value="test reply")

    from src.dao.postgresql.review.chat_store import SessionChatStore
    from src.dao.postgresql.review.feedback_store import FeedbackService

    chat = ChatService(
        SessionChatStore(mock_session),
        chat_provider=mock_provider,
        feedback_store=FeedbackService(mock_session),
    )
    service = Supervisor(chat=chat, chat_provider=mock_provider)

    with (
        patch.object(chat, "build_evidence_context", new_callable=AsyncMock, return_value="ctx"),
        patch.object(chat, "recent_history", new_callable=AsyncMock, return_value=[]),
    ):
        await service.generate_reply(
            session_id=MagicMock(),
            user_message="What is BRCA1?",
            evidence_id=MagicMock(),
        )

    mock_provider.generate.assert_awaited_once()


class TestChatCompletionsUrl:
    """The chat path must not double an existing /v1 suffix in the base URL."""

    @pytest.mark.parametrize(
        "base_url, expected",
        [
            ("https://linxi.chat/v1", "https://linxi.chat/v1/chat/completions"),
            ("https://linxi.chat/v1/", "https://linxi.chat/v1/chat/completions"),
            ("https://api.siliconflow.cn", "https://api.siliconflow.cn/v1/chat/completions"),
        ],
    )
    def test_chat_url(self, base_url: str, expected: str) -> None:
        from src.pipeline.skills.review.providers import ChatLLMProvider

        provider = object.__new__(ChatLLMProvider)
        provider._base_url = base_url
        assert provider._chat_url() == expected


class TestPromptPrefix:
    """Stable prompt content must come first so upstream caches can match it."""

    def test_messages_put_stable_prefix_before_history_and_turn(self) -> None:
        from src.pipeline.skills.review.providers import _build_messages

        messages = _build_messages(
            system_prompt="system",
            user_message="current?",
            context="EVIDENCE CARD",
            history=[
                {"role": "user", "content": "first?"},
                {"role": "assistant", "content": "first answer"},
            ],
        )

        assert messages == [
            {"role": "system", "content": "system\n\nEVIDENCE CARD"},
            {"role": "user", "content": "first?"},
            {"role": "assistant", "content": "first answer"},
            {"role": "user", "content": "current?"},
        ]

    def test_messages_without_context_or_history(self) -> None:
        from src.pipeline.skills.review.providers import _build_messages

        assert _build_messages(system_prompt="system", user_message="hi") == [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "hi"},
        ]


class TestUsageTotals:
    """Cache counters come from two different upstream fields."""

    @pytest.mark.parametrize(
        "usage, expected",
        [
            ({"prompt_tokens": 10, "completion_tokens": 2, "prompt_tokens_details": {"cached_tokens": 8}}, (10, 2, 8)),
            ({"prompt_tokens": 10, "completion_tokens": 2, "prompt_cache_hit_tokens": 7}, (10, 2, 7)),
            ({"prompt_tokens": 5}, (5, 0, 0)),
            (None, (0, 0, 0)),
        ],
    )
    def test_usage_totals(self, usage, expected: tuple[int, int, int]) -> None:
        from src.pipeline.skills.review.providers import _usage_totals

        assert _usage_totals(usage) == expected


@pytest.mark.asyncio
async def test_parse_sse_stream_captures_usage_chunk() -> None:
    """A trailing usage-only chunk fills the sink and yields no text."""
    from src.pipeline.skills.review.providers import _parse_sse_stream

    class FakeResponse:
        async def aiter_lines(self):
            yield "data: " + json.dumps({"choices": [{"delta": {"content": "hi"}}]})
            yield "data: " + json.dumps(
                {"choices": [], "usage": {"prompt_tokens": 12, "prompt_tokens_details": {"cached_tokens": 6}}}
            )
            yield "data: [DONE]"

    usage_sink: dict = {}
    chunks = [chunk async for chunk in _parse_sse_stream(FakeResponse(), usage_sink)]

    assert chunks == ["hi"]
    assert usage_sink["prompt_tokens"] == 12
