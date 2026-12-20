"""Tests for chat SSE streaming."""

from __future__ import annotations

import json
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.pipeline.skills.review.chat_service import ChatService
from src.pipeline.skills.review.supervisor import (
    SUPERVISOR_CAPABILITIES_PROMPT,
    Supervisor,
)
from src.core.tools.review.contracts import ChatAction
from src.dao.postgresql.review.chat_store import SessionChatStore
from src.dao.postgresql.review.feedback_store import FeedbackService
from src.pipeline.skills.review.providers import (
    ChatLLMProvider,
    _parse_delimited,
    _try_parse_action,
)


def _make_supervisor(db_session: AsyncSession, provider) -> Supervisor:
    """Build a Supervisor over the in-memory conversation store."""
    chat = ChatService(
        SessionChatStore(db_session),
        chat_provider=provider,
        feedback_store=FeedbackService(db_session),
    )
    return Supervisor(chat=chat, chat_provider=provider)


class TestParseDelimited:
    def test_text_only_returns_reply_and_none_action(self) -> None:
        reply, action = _parse_delimited("Hello, how can I help?")
        assert reply == "Hello, how can I help?"
        assert action is None

    def test_delimiter_with_action_json(self) -> None:
        raw = 'Found 3 results.\n<<<ACTION>>>\n{"intent": "search-evidence", "slots": {"gene": "GLA"}}'
        reply, action = _parse_delimited(raw)
        assert reply == "Found 3 results."
        assert action is not None
        assert action.intent == "search-evidence"
        assert action.slots["gene"] == "GLA"

    def test_delimiter_without_action_json(self) -> None:
        reply, action = _parse_delimited("Some text<<<ACTION>>>")
        assert reply == "Some text"
        assert action is None

    def test_empty_string(self) -> None:
        reply, action = _parse_delimited("")
        assert reply == ""
        assert action is None


class TestTryParseAction:
    def test_valid_action_json(self) -> None:
        raw = '{"intent": "search-evidence", "slots": {"gene": "GLA"}}'
        action = _try_parse_action(raw)
        assert action is not None
        assert action.intent == "search-evidence"

    def test_invalid_json_returns_none(self) -> None:
        assert _try_parse_action("not json") is None

    def test_non_dict_json_returns_none(self) -> None:
        assert _try_parse_action('"just a string"') is None

    def test_empty_string_returns_none(self) -> None:
        assert _try_parse_action("") is None

    def test_invalid_action_fields_returns_none(self) -> None:
        assert _try_parse_action('{"foo": "bar"}') is None

    def test_action_json_with_trailing_delimiter(self) -> None:
        raw = '{"intent": "search-evidence", "slots": {"gene": "GLA"}}<<<ACTION>>>'
        action = _try_parse_action(raw)
        assert action is not None
        assert action.intent == "search-evidence"
        assert action.slots["gene"] == "GLA"


class TestChatAgentPrompt:
    def test_prompt_names_supervisor(self) -> None:
        assert "You are Supervisor" in SUPERVISOR_CAPABILITIES_PROMPT

    def test_prompt_does_not_instruct_manual_navigation_for_pdf_upload(self) -> None:
        assert "Task Management page" not in SUPERVISOR_CAPABILITIES_PROMPT
        assert 'click "New Task"' not in SUPERVISOR_CAPABILITIES_PROMPT
        assert "manually open" in SUPERVISOR_CAPABILITIES_PROMPT
        assert "in-chat PDF upload control" in SUPERVISOR_CAPABILITIES_PROMPT


@pytest.mark.asyncio
class TestChatSSEEvidenceContext:
    async def test_stream_reply_format_with_evidence_context(self, db_session: AsyncSession) -> None:
        run_id, evidence_id = await self._create_test_run_with_evidence(db_session)

        async def mock_stream(*args, **kwargs):
            yield "The "
            yield "gene "
            yield "is GLA."

        provider = MagicMock()
        provider.stream = mock_stream
        service = _make_supervisor(db_session, provider)
        session = await service.create_session(processing_run_id=run_id, user_id=None)

        events = []
        async for event in service.stream_reply(
            session_id=session.chat_session_id,
            user_message="What is the gene?",
            evidence_id=evidence_id,
        ):
            events.append(event)

        text_events = [e for e in events if e["type"] == "text"]
        assert len(text_events) == 3
        assert "".join(e["content"] for e in text_events) == "The gene is GLA."

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1

    async def test_stream_reply_error_handling(self, db_session: AsyncSession) -> None:
        run_id, evidence_id = await self._create_test_run_with_evidence(db_session)

        async def mock_stream_error(*args, **kwargs):
            if False:  # pragma: no cover
                yield  # forces async-generator typing
            raise RuntimeError("LLM timeout")

        provider = MagicMock()
        provider.stream = mock_stream_error
        service = _make_supervisor(db_session, provider)
        session = await service.create_session(processing_run_id=run_id, user_id=None)

        events = []
        async for event in service.stream_reply(
            session_id=session.chat_session_id,
            user_message="What is the gene?",
            evidence_id=evidence_id,
        ):
            events.append(event)

        error_events = [e for e in events if e["type"] == "error"]
        assert len(error_events) == 1
        assert "timeout" in error_events[0]["message"].lower()

    async def test_stream_reply_passes_history_with_evidence_context(self, db_session: AsyncSession) -> None:
        """Evidence-scoped replies carry past turns so the prompt prefix can be cached."""
        captured: dict[str, object] = {}
        run_id, evidence_id = await self._create_test_run_with_evidence(db_session)

        async def mock_stream(*args, **kwargs):
            captured.update(kwargs)
            yield "GLA."

        provider = MagicMock()
        provider.stream = mock_stream
        service = _make_supervisor(db_session, provider)
        session = await service.create_session(processing_run_id=run_id, user_id=None)

        await service.append_message(session_id=session.chat_session_id, role="user", content="Hello")
        await service.append_message(session_id=session.chat_session_id, role="assistant", content="Hi")

        async for _ in service.stream_reply(
            session_id=session.chat_session_id,
            user_message="What is the gene?",
            evidence_id=evidence_id,
        ):
            pass

        assert captured["history"] == [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi"},
        ]
        assert captured["context"]

    async def test_stream_reply_persists_message(self, db_session: AsyncSession) -> None:
        run_id, evidence_id = await self._create_test_run_with_evidence(db_session)

        async def mock_stream(*args, **kwargs):
            yield "The gene is GLA."

        provider = MagicMock()
        provider.stream = mock_stream
        service = _make_supervisor(db_session, provider)
        session = await service.create_session(processing_run_id=run_id, user_id=None)

        async for _ in service.stream_reply(
            session_id=session.chat_session_id,
            user_message="What is the gene?",
            evidence_id=evidence_id,
        ):
            pass

        messages = await service.list_messages(session_id=session.chat_session_id)
        assistant_msgs = [m for m in messages if m.role == "assistant"]
        assert len(assistant_msgs) == 1
        assert assistant_msgs[0].content == "The gene is GLA."

    async def _create_test_run_with_evidence(self, session: AsyncSession) -> tuple[uuid.UUID, uuid.UUID]:
        from src.dao.postgresql.models import (
            CanonicalEvidenceItem,
            ProcessingRun,
            SourceDocument,
        )

        doc = SourceDocument(source_document_id=uuid.uuid4(), raw_metadata={})
        session.add(doc)
        await session.flush()

        run = ProcessingRun(
            processing_run_id=uuid.uuid4(),
            source_document_id=doc.source_document_id,
            run_status="completed",
        )
        session.add(run)
        await session.flush()

        evidence = CanonicalEvidenceItem(
            canonical_evidence_id=uuid.uuid4(),
            source_document_id=doc.source_document_id,
            field_id="A.gene_symbol",
            position_hash="ph",
            text_hash="th",
            entity_scope_hash="esh",
            current_best_status="found",
            active_payload={"value": "GLA", "group_id": "g1"},
            review_status="provisional",
            current_best_confidence=0.9,
        )
        session.add(evidence)
        await session.flush()

        return run.processing_run_id, evidence.canonical_evidence_id


@pytest.mark.asyncio
class TestChatRouterEnvelope:
    async def test_emits_text_then_done_when_action_is_null(self, db_session: AsyncSession) -> None:
        async def mock_stream(*args, **kwargs):
            yield ("Could you share the PMID or PDF?", None)

        provider = MagicMock()
        provider.route_intent_stream = mock_stream
        service = _make_supervisor(db_session, provider)
        session = await service.create_session(processing_run_id=None, user_id=None)

        events = []
        async for event in service.stream_reply(
            session_id=session.chat_session_id,
            user_message="I want to extract evidence",
            evidence_id=None,
        ):
            events.append(event)

        types = [e["type"] for e in events]
        assert types == ["text", "done"]
        assert events[0]["content"] == "Could you share the PMID or PDF?"

    async def test_emits_action_event_after_final_confirmation(self, db_session: AsyncSession) -> None:
        async def mock_stream(*args, **kwargs):
            yield (
                "Review the task below.",
                ChatAction(
                    intent="confirm-pipeline",
                    slots={"source_type": "online", "query": "PMID:34521984"},
                ),
            )

        provider = MagicMock()
        provider.route_intent_stream = mock_stream
        service = _make_supervisor(db_session, provider)
        session = await service.create_session(processing_run_id=None, user_id=None)

        events = []
        async for event in service.stream_reply(
            session_id=session.chat_session_id,
            user_message="Yes",
            evidence_id=None,
        ):
            events.append(event)

        types = [e["type"] for e in events]
        assert types == ["text", "action", "done"], events

        action_event = events[1]
        assert action_event["intent"] == "confirm-pipeline"
        assert action_event["slots"]["query"] == "PMID:34521984"

    @pytest.mark.parametrize(
        "command, expected_reply",
        [
            (
                "Start an online evidence pipeline. Identifier: PMID 28499369. "
                "Use bilingual extraction and source-grounded evidence review.",
                "Review the task below.",
            ),
            ("请启动在线证据流水线：PMID 28499369，双语提取与原文核证。", "请核对下方任务草稿。"),
        ],
    )
    async def test_complete_pmid_request_persists_one_confirmation_without_model(
        self,
        db_session: AsyncSession,
        command: str,
        expected_reply: str,
    ) -> None:
        provider = MagicMock()
        provider.route_intent_stream.side_effect = AssertionError("A complete PMID command must not require a model")
        service = _make_supervisor(db_session, provider)
        session = await service.create_session(processing_run_id=None)

        events = [
            event
            async for event in service.stream_reply(
                session_id=session.chat_session_id,
                user_message=command,
            )
        ]

        assert events == [
            {"type": "text", "content": expected_reply},
            {
                "type": "action",
                "intent": "confirm-pipeline",
                "slots": {
                    "source_type": "online",
                    "query": "PMID 28499369",
                    "identifiers": "28499369",
                    "workflow": "bilingual-source-review",
                },
            },
            {"type": "done"},
        ]
        [message] = await service.list_messages(session_id=session.chat_session_id)
        assert message.action == ChatAction(intent="confirm-pipeline", slots=events[1]["slots"])

    async def test_scoped_pmid_request_reaches_router_without_dropping_scope(self, db_session: AsyncSession) -> None:
        command = "Run evidence pipeline on PMID 28499369 for BRCA1 only."
        action = ChatAction(
            intent="confirm-pipeline",
            slots={
                "source_type": "online",
                "identifiers": "28499369",
                "gene_symbol": "BRCA1",
            },
        )

        async def route(*, user_message, **_):
            assert user_message == command
            yield ("Review the task below.", action)

        service = _make_supervisor(db_session, MagicMock(route_intent_stream=route))
        session = await service.create_session(processing_run_id=None)

        events = [
            event
            async for event in service.stream_reply(
                session_id=session.chat_session_id,
                user_message=command,
            )
        ]

        assert events[1] == {"type": "action", "intent": "confirm-pipeline", "slots": action.slots}

    async def test_persists_action_alongside_message(self, db_session: AsyncSession) -> None:
        async def mock_stream(*args, **kwargs):
            yield (
                "Showing the in-chat PDF upload control.",
                ChatAction(intent="confirm-pipeline", slots={"source_type": "local"}),
            )

        provider = MagicMock()
        provider.route_intent_stream = mock_stream
        service = _make_supervisor(db_session, provider)
        session = await service.create_session(processing_run_id=None, user_id=None)

        async for _ in service.stream_reply(
            session_id=session.chat_session_id,
            user_message="Upload a PDF",
            evidence_id=None,
        ):
            pass

        messages = await service.list_messages(session_id=session.chat_session_id)
        assistant_msgs = [m for m in messages if m.role == "assistant"]
        assert len(assistant_msgs) == 1
        assert assistant_msgs[0].action is not None
        assert assistant_msgs[0].action.intent == "confirm-pipeline"
        assert assistant_msgs[0].action.slots["source_type"] == "local"

    async def test_increments_text_chunks_before_action(self, db_session: AsyncSession) -> None:
        """Text chunks are forwarded as SSE events before the final tuple."""

        async def mock_stream(*args, **kwargs):
            yield "Sure, "
            yield "I can "
            yield "help with that."
            yield (
                "",
                ChatAction(
                    intent="search-evidence",
                    slots={"gene": "GLA"},
                ),
            )

        provider = MagicMock()
        provider.route_intent_stream = mock_stream
        service = _make_supervisor(db_session, provider)
        session = await service.create_session(processing_run_id=None, user_id=None)

        events = []
        async for event in service.stream_reply(
            session_id=session.chat_session_id,
            user_message="Search for GLA",
            evidence_id=None,
        ):
            events.append(event)

        text_events = [e for e in events if e["type"] == "text"]
        assert len(text_events) == 3
        assert "".join(e["content"] for e in text_events) == "Sure, I can help with that."

        types = [e["type"] for e in events]
        assert types == ["text", "text", "text", "action", "done"]

    async def test_increments_text_then_action_persists_full_reply(self, db_session: AsyncSession) -> None:
        """The persisted message contains the full accumulated reply text."""

        async def mock_stream(*args, **kwargs):
            yield "Searching for "
            yield "BRCA1 evidence."
            yield (
                "",
                ChatAction(intent="search-evidence", slots={"gene": "BRCA1"}),
            )

        provider = MagicMock()
        provider.route_intent_stream = mock_stream
        service = _make_supervisor(db_session, provider)
        session = await service.create_session(processing_run_id=None, user_id=None)

        async for _ in service.stream_reply(
            session_id=session.chat_session_id,
            user_message="Find BRCA1 evidence",
            evidence_id=None,
        ):
            pass

        messages = await service.list_messages(session_id=session.chat_session_id)
        assistant_msgs = [m for m in messages if m.role == "assistant"]
        assert len(assistant_msgs) == 1
        assert assistant_msgs[0].content == "Searching for BRCA1 evidence."
        assert assistant_msgs[0].action is not None
        assert assistant_msgs[0].action.intent == "search-evidence"

    async def test_router_history_excludes_current_posted_user_message(self, db_session: AsyncSession) -> None:
        """The current POSTed user turn is passed as user_message, not duplicated in history."""
        captured: dict[str, object] = {}

        async def mock_stream(*args, **kwargs):
            captured.update(kwargs)
            yield ("Ready to review the upload target.", None)

        provider = MagicMock()
        provider.generate = AsyncMock(return_value="Upload request")
        provider.route_intent_stream = mock_stream
        service = _make_supervisor(db_session, provider)
        session = await service.create_session(processing_run_id=None, user_id=None)

        await service.append_message(
            session_id=session.chat_session_id,
            role="user",
            content="Hello",
        )
        await service.append_message(
            session_id=session.chat_session_id,
            role="assistant",
            content="Hi, how can I help?",
        )
        await service.append_message(
            session_id=session.chat_session_id,
            role="user",
            content="I want to upload a PDF",
        )

        async for _ in service.stream_reply(
            session_id=session.chat_session_id,
            user_message="I want to upload a PDF",
            evidence_id=None,
        ):
            pass

        assert captured["user_message"] == "I want to upload a PDF"
        assert captured["history"] == [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi, how can I help?"},
        ]


@pytest.mark.parametrize(
    "payload_text, expected_tail",
    [
        ("abcdefghijklmnopqrstuvwxyz", "abcdefghijklmnopqrstuvwxyz"),
        (
            'Review the draft.<<<ACTION>>>\n{{"intent": "confirm-pipeline", "slots": {{"source_type": "online"}}}}',
            "Review the draft.\n\nThe action could not be prepared. No task was submitted. Please retry this request.",
        ),
    ],
)
@pytest.mark.asyncio
async def test_route_intent_stream_reports_invalid_action_without_repeating_text(
    payload_text: str,
    expected_tail: str,
) -> None:
    """An invalid action does not leave a silent or repeated streamed reply."""

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        async def aiter_lines(self):
            yield "data: " + json.dumps({"choices": [{"delta": {"content": payload_text}}]})

    class FakeContext:
        async def __aenter__(self):
            return FakeResponse()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    provider = object.__new__(ChatLLMProvider)
    provider._model = "test-model"
    provider._ensure_configured = lambda name: None  # type: ignore[method-assign]
    provider._build_payload = lambda **kwargs: {}  # type: ignore[method-assign]
    provider._stream_chat = lambda payload: FakeContext()  # type: ignore[method-assign]

    parts: list[str] = []
    async for item in provider.route_intent_stream(
        system_prompt="test",
        user_message="test",
    ):
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, tuple):
            parts.append(item[0])
            assert item[1] is None

    assert "".join(parts) == expected_tail
