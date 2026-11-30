"""Tests for the Phase 3 source-fact-chain adapter."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.runs.contracts import (
    ParseOutput,
    PhaseStatus,
    PhaseStatusDetail,
    PipelineGraphState,
    PipelineMode,
    SkipStandardizationReason,
    SourceType,
)
from src.pipeline.graph.phases.fact_chain import FactChainAdapter
from src.core.tools.extraction.contracts import (
    DualEvidenceExtractionResult,
    ExtractionTarget,
)
from src.pipeline.skills.extraction.service import SourceFactChainService
from src.pipeline.skills.runtime.llm import ProviderError

GENE_QUOTE = "先证者携带BRCA1变异。"
PHENOTYPE_QUOTE = "患者表现为严重肌张力低下。"


class StubProvider:
    def __init__(self, facts: list[dict[str, object]]) -> None:
        self.facts = facts
        self.calls: list[str] = []

    def invoke(self, *, stage: str, model_id: str, prompt: str, payload: str) -> str:
        self.calls.append(stage)
        data = json.loads(payload)
        if stage == "extract":
            window_text = str(data["window_text"])
            return json.dumps(
                {"facts": [fact for fact in self.facts if str(fact["quote"]) in window_text]},
                ensure_ascii=False,
            )
        if stage == "verify":
            return json.dumps(
                {
                    "verdicts": [
                        {"fact_id": item["fact_id"], "label": "supported", "reason": "in window"}
                        for item in data["items"]
                    ]
                }
            )
        if stage == "translate":
            return json.dumps(
                {
                    "translations": [
                        {"fact_id": item["fact_id"], "english_text": f"EN:{item['raw_value']}"}
                        for item in data["items"]
                    ]
                }
            )
        raise ProviderError(f"unexpected stage {stage}")


def sample_text() -> str:
    filler = "背景介绍，无临床事实。" * 8
    return f"{filler}{GENE_QUOTE} {filler}{PHENOTYPE_QUOTE} {filler}"


def sample_facts() -> list[dict[str, object]]:
    return [
        {
            "field_id": "A.gene_symbol",
            "raw_value": "BRCA1",
            "polarity": "positive",
            "subject_status": "unknown",
            "subject_id": None,
            "quote": GENE_QUOTE,
        },
        {
            "field_id": "B.clinical_phenotypes",
            "raw_value": "严重肌张力低下",
            "polarity": "positive",
            "subject_status": "unknown",
            "subject_id": None,
            "quote": PHENOTYPE_QUOTE,
        },
    ]


@pytest.fixture
def parsed_state(tmp_path: Path) -> PipelineGraphState:
    text = sample_text()
    metadata = {
        "pages": [{"page_number": 1, "markdown": text}],
        "content_blocks": [{"type": "text", "page_idx": 0, "text": text}],
    }
    metadata_path = tmp_path / "metadata.json"
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    md_path = tmp_path / "doc.md"
    md_path.write_text(text, encoding="utf-8")
    return PipelineGraphState(
        processing_run_id="run-1",
        source_document_id="doc-1",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
        parsing_output=ParseOutput(
            md_path=str(md_path),
            metadata_path=str(metadata_path),
            output_dir=str(tmp_path),
            images_dir=None,
        ),
        extraction_target=ExtractionTarget(gene_symbol="BRCA1", disease_name="breast cancer"),
    )


class _TranslatedBlock:
    """Minimal translated content block with the adapter's expected API."""

    def __init__(self, text: str) -> None:
        self.text = text

    def to_dict(self) -> dict[str, object]:
        """Return the persisted block shape."""
        return {"type": "text", "page_idx": 0, "text": self.text}


class StubTranslationService:
    """Return a deterministic full-document translation without an LLM call."""

    async def run(self, pages, content_blocks=None):
        del pages, content_blocks
        return SimpleNamespace(
            translated_english="TRANSLATED DOCUMENT",
            translated_blocks=[_TranslatedBlock("TRANSLATED DOCUMENT")],
            translation_warnings=[],
        )


def build_adapter(
    tmp_path: Path,
    facts: list[dict[str, object]],
    *,
    window_chars: int = 300,
    window_overlap: int = 60,
) -> tuple[FactChainAdapter, StubProvider]:
    provider = StubProvider(facts)
    cfg = SimpleNamespace(
        llm=SimpleNamespace(model="fast-model"),
        reasoning=SimpleNamespace(model="reasoning-model"),
    )
    service = SourceFactChainService(
        cfg,
        provider=provider,
        window_chars=window_chars,
        window_overlap=window_overlap,
    )
    return (
        FactChainAdapter(
            service,
            output_root=tmp_path / "runs",
            translation_service=StubTranslationService(),
        ),
        provider,
    )


@pytest.mark.asyncio
async def test_adapter_runs_chain_and_persists_bilingual_artifacts(
    parsed_state: PipelineGraphState,
    tmp_path: Path,
) -> None:
    adapter, provider = build_adapter(tmp_path, sample_facts())

    state = await adapter.run(parsed_state)

    assert state.fact_chain_status.status == PhaseStatus.COMPLETED
    output = state.fact_chain_output
    assert output is not None
    assert output.source_language == "zh"
    assert output.translated_text == "TRANSLATED DOCUMENT"
    assert output.translated_blocks == [
        {"type": "text", "page_idx": 0, "text": "TRANSLATED DOCUMENT"}
    ]
    translated_json = json.loads(Path(output.translated_json_path).read_text(encoding="utf-8"))
    assert translated_json["formatted_text"] == "TRANSLATED DOCUMENT"
    assert translated_json["blocks"][0]["text"] == "TRANSLATED DOCUMENT"
    assert state.fact_chain_status.summary["full_text_translation"] == "completed"
    assert state.fact_chain_status.summary["translation"]["status"] == "completed"
    assert state.fact_chain_status.summary["translation"]["translated_chars"] == len(
        "TRANSLATED DOCUMENT"
    )
    quality = translated_json["metadata"]["translation_quality"]
    assert quality["status"] == "completed"
    assert quality["redaction_count"] == 0
    assert output.original_text == sample_text()
    assert output.original_blocks
    assert output.bilingual_rows_path and Path(output.bilingual_rows_path).exists()
    assert output.source_facts_path and Path(output.source_facts_path).exists()
    assert output.chain_run_path and Path(output.chain_run_path).exists()

    extraction = DualEvidenceExtractionResult.model_validate_json(
        Path(output.extraction_result_path).read_text(encoding="utf-8")
    )
    assert {item.field_id for item in extraction.original_result.evidence_items} == {
        "A.gene_symbol",
        "B.clinical_phenotypes",
    }
    translated = {item.field_id: item.value for item in extraction.translated_result.evidence_items}
    assert translated["B.clinical_phenotypes"] == "EN:严重肌张力低下"

    assert state.fact_chain_status.summary is not None
    assert state.fact_chain_status.summary["route"] == "source_fact_chain"
    assert state.fact_chain_status.summary["facts"] == 2
    assert state.fact_chain_status.summary["supported_facts"] == 2
    assert state.skip_standardization_reason is None
    assert provider.calls.count("translate") >= 1  # non-English source translates presented facts


class FailingTranslationService:
    """Simulate a provider failure without affecting fact extraction."""

    async def run(self, pages, content_blocks=None):
        del pages, content_blocks
        raise RuntimeError("translation timeout")


@pytest.mark.asyncio
async def test_adapter_records_translation_failure_without_failing_phase(
    parsed_state: PipelineGraphState,
    tmp_path: Path,
) -> None:
    adapter, _ = build_adapter(tmp_path, sample_facts())
    adapter._translation_service = FailingTranslationService()

    state = await adapter.run(parsed_state)

    assert state.fact_chain_status.status == PhaseStatus.COMPLETED
    assert state.fact_chain_status.summary is not None
    translation = state.fact_chain_status.summary["translation"]
    assert translation["status"] == "failed"
    assert "translation timeout" in translation["error"]
    assert state.fact_chain_output is not None
    translated_json = json.loads(
        Path(state.fact_chain_output.translated_json_path).read_text(encoding="utf-8")
    )
    assert translated_json["metadata"]["translation_quality"]["status"] == "failed"


@pytest.mark.asyncio
async def test_adapter_retry_reuses_persisted_chain_run(
    parsed_state: PipelineGraphState,
    tmp_path: Path,
) -> None:
    adapter, provider = build_adapter(tmp_path, sample_facts())
    state = await adapter.run(parsed_state)
    first_calls = len(provider.calls)

    state.fact_chain_status = PhaseStatusDetail()
    state = await adapter.run(state)

    assert len(provider.calls) == first_calls
    assert state.fact_chain_output is not None
    assert state.fact_chain_status.summary is not None
    assert state.fact_chain_status.summary["facts"] == 2


@pytest.mark.asyncio
async def test_adapter_marks_document_not_relevant_when_no_supported_fact(
    parsed_state: PipelineGraphState,
    tmp_path: Path,
) -> None:
    adapter, _ = build_adapter(tmp_path, [])

    state = await adapter.run(parsed_state)

    assert state.fact_chain_status.status == PhaseStatus.COMPLETED
    assert state.skip_standardization_reason == SkipStandardizationReason.NOT_RELEVANT
    assert state.fact_chain_output is not None
    extraction = DualEvidenceExtractionResult.model_validate_json(
        Path(state.fact_chain_output.extraction_result_path).read_text(encoding="utf-8")
    )
    assert extraction.original_result.evidence_items == []


@pytest.mark.asyncio
async def test_adapter_rebuilds_empty_persisted_run_and_clears_skip_reason(
    parsed_state: PipelineGraphState,
    tmp_path: Path,
) -> None:
    empty_adapter, _ = build_adapter(tmp_path, [])
    state = await empty_adapter.run(parsed_state)
    assert state.skip_standardization_reason == SkipStandardizationReason.NOT_RELEVANT

    adapter, provider = build_adapter(tmp_path, sample_facts())
    state.fact_chain_status = PhaseStatusDetail()
    state = await adapter.run(state)

    assert provider.calls  # an empty run is never reused
    assert state.fact_chain_status.summary is not None
    assert state.fact_chain_status.summary["supported_facts"] == 2
    assert state.skip_standardization_reason is None


@pytest.mark.asyncio
async def test_adapter_rebuilds_when_chain_config_changes(
    parsed_state: PipelineGraphState,
    tmp_path: Path,
) -> None:
    first_adapter, _ = build_adapter(tmp_path, sample_facts(), window_chars=300)
    state = await first_adapter.run(parsed_state)

    adapter, provider = build_adapter(tmp_path, sample_facts(), window_chars=400)
    state.fact_chain_status = PhaseStatusDetail()
    state = await adapter.run(state)

    assert provider.calls
    assert state.fact_chain_status.summary is not None
    assert state.fact_chain_status.summary["supported_facts"] == 2


@pytest.mark.asyncio
async def test_adapter_rebuilds_when_source_changes(
    parsed_state: PipelineGraphState,
    tmp_path: Path,
) -> None:
    adapter, _ = build_adapter(tmp_path, sample_facts())
    state = await adapter.run(parsed_state)

    new_text = "背景介绍。先证者携带TP53变异。"
    new_fact = {
        "field_id": "A.gene_symbol",
        "raw_value": "TP53",
        "polarity": "positive",
        "subject_status": "unknown",
        "subject_id": None,
        "quote": "先证者携带TP53变异。",
    }
    assert state.parsing_output is not None
    Path(state.parsing_output.metadata_path).write_text(
        json.dumps({"pages": [{"page_number": 1, "markdown": new_text}], "content_blocks": []}),
        encoding="utf-8",
    )
    Path(state.parsing_output.md_path).write_text(new_text, encoding="utf-8")

    adapter, provider = build_adapter(tmp_path, [new_fact])
    state.fact_chain_status = PhaseStatusDetail()
    state = await adapter.run(state)

    assert provider.calls
    extraction = DualEvidenceExtractionResult.model_validate_json(
        Path(state.fact_chain_output.extraction_result_path).read_text(encoding="utf-8")
    )
    assert [item.value for item in extraction.original_result.evidence_items] == ["TP53"]


@pytest.mark.asyncio
async def test_adapter_regenerates_jsonl_artifacts_on_reuse(
    parsed_state: PipelineGraphState,
    tmp_path: Path,
) -> None:
    adapter, provider = build_adapter(tmp_path, sample_facts())
    state = await adapter.run(parsed_state)
    assert state.fact_chain_output is not None
    artifacts = [
        Path(state.fact_chain_output.source_facts_path),
        Path(state.fact_chain_output.bilingual_rows_path),
    ]
    for artifact in artifacts:
        artifact.unlink()
    first_calls = len(provider.calls)

    state.fact_chain_status = PhaseStatusDetail()
    state = await adapter.run(state)

    assert len(provider.calls) == first_calls  # persisted run reused
    assert all(artifact.exists() and artifact.read_text(encoding="utf-8").strip() for artifact in artifacts)


@pytest.mark.asyncio
async def test_adapter_force_rebuild_reruns_provider(
    parsed_state: PipelineGraphState,
    tmp_path: Path,
) -> None:
    adapter, provider = build_adapter(tmp_path, sample_facts())
    state = await adapter.run(parsed_state)
    first_calls = len(provider.calls)

    state.fact_chain_status = PhaseStatusDetail()
    state = await adapter.run(state, force_rebuild=True)

    assert len(provider.calls) > first_calls
    assert state.skip_standardization_reason is None
