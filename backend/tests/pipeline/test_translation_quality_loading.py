"""Tests for loading persisted translation quality from pipeline output."""

from __future__ import annotations

import json
from pathlib import Path

from src.core.tools.review.search_blocks import load_translation_quality_from_dir


def test_load_translation_quality_from_dir_reads_metadata(tmp_path: Path) -> None:
    (tmp_path / "translated.json").write_text(
        json.dumps(
            {
                "metadata": {
                    "translation_quality": {
                        "status": "completed",
                        "provider": "tokenhub.example",
                        "model": "hy-mt3-pro",
                        "duration_seconds": 19.2,
                        "source_chars": 120,
                        "translated_chars": 130,
                        "block_coverage": 0.9,
                        "untranslated_cjk_ratio": 0.01,
                        "redaction_count": 2,
                        "terminology_size": 5,
                        "terminology_hits": 3,
                        "warnings": ["manual_review: 1 blocks flagged"],
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    quality = load_translation_quality_from_dir(str(tmp_path))

    assert quality is not None
    assert quality.provider == "tokenhub.example"
    assert quality.model == "hy-mt3-pro"
    assert quality.duration_seconds == 19.2
    assert quality.terminology_hits == 3


def test_load_translation_quality_from_dir_returns_none_without_metadata(tmp_path: Path) -> None:
    (tmp_path / "translated.json").write_text('{"formatted_text": "English"}', encoding="utf-8")
    assert load_translation_quality_from_dir(str(tmp_path)) is None
