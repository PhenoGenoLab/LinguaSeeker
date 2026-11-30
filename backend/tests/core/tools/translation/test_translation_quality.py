"""Tests for persisted full-document translation quality metrics."""

from __future__ import annotations

from src.core.tools.translation.quality import compute_translation_quality


def test_compute_translation_quality_reports_coverage_residue_and_glossary() -> None:
    quality = compute_translation_quality(
        status="completed",
        source_text="MECP2基因存在突变，患者[REDACTED]。",
        translated_text="A MECP2 mutation was found; age [REDACTED].",
        source_blocks=[
            {"type": "text", "text": "source one"},
            {"type": "text", "text": "source two"},
            {"type": "image", "text": ""},
        ],
        translated_blocks=[
            {"type": "text", "text": "translated one"},
            {"type": "title", "text": "translated title"},
        ],
        terminology_map={"MECP2": "MECP2", "突变": "mutation", "未命中": "absent"},
        provider="tokenhub.example",
        model="hy-mt3-pro",
        duration_seconds=12.5,
        warnings=["manual_review: 1 blocks flagged"],
    )

    assert quality.status == "completed"
    assert quality.block_coverage == 1.0
    assert quality.untranslated_cjk_ratio == 0.0
    assert quality.redaction_count == 1
    assert quality.terminology_hits == 2
    assert quality.terminology_size == 3
    assert quality.provider == "tokenhub.example"
    assert quality.model == "hy-mt3-pro"
    assert quality.warnings == ["manual_review: 1 blocks flagged"]


def test_compute_translation_quality_flags_cjk_residue_and_failure() -> None:
    quality = compute_translation_quality(
        status="failed",
        source_text="中文原文",
        translated_text="English 中文残留",
        source_blocks=[{"type": "text", "text": "中文原文"}],
        translated_blocks=[],
        error="RuntimeError: timeout",
    )

    assert quality.block_coverage == 0.0
    assert quality.untranslated_cjk_ratio is not None
    assert quality.untranslated_cjk_ratio > 0
    assert quality.error == "RuntimeError: timeout"
    assert any(warning.startswith("low_block_coverage") for warning in quality.warnings)
