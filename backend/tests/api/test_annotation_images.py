"""The document API serves only files from Agent-owned image directories."""

from pathlib import Path

import pytest

from src.api.v1 import annotations


@pytest.mark.parametrize("root", ["backend/output/cross_lingual", "data/annotation"])
def test_document_image_is_resolved_inside_agent(root: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(annotations, "_PROJECT_ROOT", tmp_path)
    image = tmp_path / root / "case/images/example.jpg"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"agent")
    assert annotations._resolve_document_image(image.name) == image
    assert annotations._resolve_document_image("*.jpg") is None


def test_document_image_never_reads_evaluation_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    agent = tmp_path / "LinguaSeeker"
    monkeypatch.setattr(annotations, "_PROJECT_ROOT", agent)
    evaluation = tmp_path / "LinguaSeeker_eval/benchmark"
    private = evaluation / "annotation/case/images/example.jpg"
    private.parent.mkdir(parents=True)
    private.write_bytes(b"private fixture")
    agent.mkdir()
    (agent / "benchmark").symlink_to(evaluation, target_is_directory=True)
    assert annotations._resolve_document_image(private.name) is None
    images = agent / "data/annotation/case/images"
    images.mkdir(parents=True)
    (images / private.name).symlink_to(private)
    assert annotations._resolve_document_image(private.name) is None
    assert annotations._resolve_document_image("../example.jpg") is None
