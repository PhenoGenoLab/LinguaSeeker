"""Screening decisions through the variant-case MCP classifier."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pymupdf
import pytest

from src.core.adapters.mcp.variant_case import DocumentScreening, HeadVerdict
from src.core.config import Settings
from src.core.tools.acquisition.screening import (
    ScreeningInput,
    accepts,
    detect_language,
    screen_documents,
    screening_enabled,
)


def _pdf(path, text="MECP2 c.502C>T in a patient with Rett syndrome"):
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 60), text, fontsize=9)
        doc.save(path)
    return str(path)


def _settings(**kwargs) -> Settings:
    base = {
        "mcp_variant_case_enabled": True,
        "mcp_variant_case_url": "http://127.0.0.1:8010/mcp",
        "screening_enabled": True,
    }
    base.update(kwargs)
    return Settings(**base)


def _decision(doc_id: str, case: float, variant: float) -> DocumentScreening:
    return DocumentScreening(
        doc_id=doc_id,
        case=HeadVerdict(score=case, decision="case" if case >= 0.877 else "non-case", threshold=0.877),
        variant=HeadVerdict(
            score=variant,
            decision="variant" if variant >= 0.687 else "no_variant",
            threshold=0.687,
        ),
        final="case_variant",
    )


def test_screening_settings_build_nested_config():
    settings = _settings(screening_require_case=False)

    assert settings.screening.enabled is True
    assert settings.screening.require_case is False
    assert settings.screening.require_variant is True
    assert settings.mcp.variant_case.enabled is True
    assert settings.mcp.variant_case.tool == "classify_documents"


def test_accepts_requires_both_heads():
    settings = _settings()

    assert accepts(_decision("0", 0.93, 0.81), settings) is True
    assert accepts(_decision("0", 0.93, 0.50), settings) is False
    assert accepts(_decision("0", 0.50, 0.81), settings) is False

    settings.screening.require_variant = False
    assert accepts(_decision("0", 0.93, 0.50), settings) is True


def test_screening_requires_enabled_service():
    assert screening_enabled(_settings()) is True
    assert screening_enabled(_settings(mcp_variant_case_enabled=False)) is False
    assert screening_enabled(_settings(screening_enabled=False)) is False


def test_detect_language_uses_chinese_ratio():
    assert detect_language("患者 MECP2 基因突变导致 RTT 综合征") == "zh"
    assert detect_language("MECP2 mutation in a patient") == "en"
    assert detect_language("任何文本", fallback="es") == "es"


@pytest.mark.asyncio
async def test_screen_documents_filters_rejected(tmp_path, monkeypatch):
    settings = _settings()
    accept_path = _pdf(tmp_path / "a.pdf")
    reject_path = _pdf(tmp_path / "b.pdf")
    classify = AsyncMock(
        return_value=(
            _decision("0", 0.95, 0.90),
            _decision("1", 0.40, 0.90),
        )
    )
    monkeypatch.setattr(
        "src.core.tools.acquisition.screening.McpVariantCaseClient.classify", classify,
    )

    batch = await screen_documents(
        settings,
        [
            ScreeningInput(doc_id="0", path=accept_path, language="en"),
            ScreeningInput(doc_id="1", path=reject_path, language="en"),
        ],
    )

    assert batch.error is None
    assert batch.accepted == frozenset({"0"})
    assert batch.decisions["1"].case.decision == "non-case"
    assert classify.await_count == 1


@pytest.mark.asyncio
async def test_screen_documents_keeps_on_service_failure(tmp_path, monkeypatch):
    settings = _settings()
    path = _pdf(tmp_path / "a.pdf")
    monkeypatch.setattr(
        "src.core.tools.acquisition.screening.McpVariantCaseClient.classify",
        AsyncMock(side_effect=OSError("connection refused")),
    )

    batch = await screen_documents(settings, [ScreeningInput(doc_id="0", path=path)])

    assert batch.accepted == frozenset({"0"})
    assert batch.error == "connection refused"


@pytest.mark.asyncio
async def test_screen_documents_keeps_unreadable_pdf(tmp_path, monkeypatch):
    settings = _settings()
    path = str(tmp_path / "empty.pdf")
    with pymupdf.open() as doc:
        doc.new_page()
        doc.save(path)
    classify = AsyncMock()
    monkeypatch.setattr(
        "src.core.tools.acquisition.screening.McpVariantCaseClient.classify", classify,
    )

    batch = await screen_documents(settings, [ScreeningInput(doc_id="0", path=path)])

    assert batch.accepted == frozenset({"0"})
    assert classify.await_count == 0
    assert any("screening_text_unavailable" in warning for warning in batch.warnings)
