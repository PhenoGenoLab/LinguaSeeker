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
from src.pipeline.runtime.llm import ProviderError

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


def filler_text() -> str:
    """Document text without gene, variant or numeric signals."""
    return "背景介绍，无临床事实。" * 8


def rewrite_document(state: PipelineGraphState, text: str) -> None:
    """Replace the parsed document the adapter reads with ``text``."""
    assert state.parsing_output is not None
    metadata = {
        "pages": [{"page_number": 1, "markdown": text}],
        "content_blocks": [{"type": "text", "page_idx": 0, "text": text}],
    }
    Path(state.parsing_output.metadata_path).write_text(json.dumps(metadata), encoding="utf-8")
    Path(state.parsing_output.md_path).write_text(text, encoding="utf-8")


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
async def test_default_chain_output_uses_agent_pipeline_data(
    parsed_state: PipelineGraphState, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from src.pipeline.graph.phases import fact_chain

    root = tmp_path / "agent/data/pipeline"
    monkeypatch.setattr(fact_chain, "PIPELINE_DATA_ROOT", root)
    monkeypatch.chdir(tmp_path)
    cfg = SimpleNamespace(llm=SimpleNamespace(model="fast-model"), reasoning=SimpleNamespace(model="reasoning-model"))
    service = SourceFactChainService(cfg, provider=StubProvider(sample_facts()))
    adapter = FactChainAdapter(service, translation_service=StubTranslationService())
    result = await adapter.run(parsed_state)
    expected = root / parsed_state.processing_run_id / "fact_chain" / parsed_state.source_document_id
    assert result.fact_chain_output is not None
    assert Path(result.fact_chain_output.chain_run_path) == expected / "chain_run.json"
    assert (expected / "chain_run.json").is_file()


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
    assert output.translated_blocks == [{"type": "text", "page_idx": 0, "text": "TRANSLATED DOCUMENT"}]
    translated_json = json.loads(Path(output.translated_json_path).read_text(encoding="utf-8"))
    assert translated_json["formatted_text"] == "TRANSLATED DOCUMENT"
    assert translated_json["blocks"][0]["text"] == "TRANSLATED DOCUMENT"
    assert state.fact_chain_status.summary["full_text_translation"] == "completed"
    assert state.fact_chain_status.summary["translation"]["status"] == "completed"
    assert state.fact_chain_status.summary["translation"]["translated_chars"] == len("TRANSLATED DOCUMENT")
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
    translated_json = json.loads(Path(state.fact_chain_output.translated_json_path).read_text(encoding="utf-8"))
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
    # Deterministic rules do find the BRCA1 mention in the shared fixture, so this
    # path needs a document without rule signals to stay about the model reply.
    rewrite_document(parsed_state, filler_text())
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
    rewrite_document(parsed_state, filler_text())
    empty_adapter, _ = build_adapter(tmp_path, [])
    state = await empty_adapter.run(parsed_state)
    assert state.skip_standardization_reason == SkipStandardizationReason.NOT_RELEVANT
    rewrite_document(parsed_state, sample_text())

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


AGE_QUOTES = (
    "首次就诊时年龄为48岁。",
    "另一处记录为52岁。",
)


@pytest.mark.asyncio
async def test_adapter_writes_event_and_conflict_artifacts(parsed_state: PipelineGraphState, tmp_path: Path) -> None:
    text = "".join(f"背景介绍。{quote}" for quote in AGE_QUOTES) + "背景介绍。"
    rewrite_document(parsed_state, text)
    facts = [
        {
            "field_id": "B.age_of_onset",
            "raw_value": "48岁",
            "polarity": "positive",
            "subject_status": "unknown",
            "subject_id": None,
            "quote": AGE_QUOTES[0],
        },
        {
            "field_id": "B.age_of_onset",
            "raw_value": "52岁",
            "polarity": "positive",
            "subject_status": "unknown",
            "subject_id": None,
            "quote": AGE_QUOTES[1],
        },
    ]
    adapter, _ = build_adapter(tmp_path, facts)

    state = await adapter.run(parsed_state)

    output = state.fact_chain_output
    assert output is not None
    assert output.events_path and Path(output.events_path).exists()
    assert output.event_relations_path and Path(output.event_relations_path).exists()
    assert output.conflicts_path and Path(output.conflicts_path).exists()
    events = [json.loads(line) for line in Path(output.events_path).read_text(encoding="utf-8").splitlines()]
    conflicts = [json.loads(line) for line in Path(output.conflicts_path).read_text(encoding="utf-8").splitlines()]
    assert events and all(event["fact_ids"] for event in events)
    assert len(conflicts) == 1
    assert conflicts[0]["status"] == "unresolved"
    assert {claim["raw_value"] for claim in conflicts[0]["claims"]} == {"48岁", "52岁"}
    summary = state.fact_chain_status.summary
    assert summary is not None
    assert summary["events"] == len(events)
    assert summary["conflicts"] == 1


class _RecordingFactStore:
    def __init__(self, *, broken: bool = False) -> None:
        self.calls: list[tuple[str, object, tuple]] = []
        self.broken = broken

    async def save_timeline(self, *, document_id, timeline, conflicts) -> None:
        if self.broken:
            raise RuntimeError("database unavailable")
        self.calls.append((document_id, timeline, tuple(conflicts)))


def age_facts() -> list[dict[str, object]]:
    return [
        {
            "field_id": "B.age_of_onset",
            "raw_value": "48岁",
            "polarity": "positive",
            "subject_status": "unknown",
            "subject_id": None,
            "quote": AGE_QUOTES[0],
        },
        {
            "field_id": "B.age_of_onset",
            "raw_value": "52岁",
            "polarity": "positive",
            "subject_status": "unknown",
            "subject_id": None,
            "quote": AGE_QUOTES[1],
        },
    ]


def age_document(state: PipelineGraphState) -> None:
    rewrite_document(state, "".join(f"背景介绍。{quote}" for quote in AGE_QUOTES))


@pytest.mark.asyncio
async def test_adapter_persists_the_timeline_for_review(parsed_state: PipelineGraphState, tmp_path: Path) -> None:
    age_document(parsed_state)
    store = _RecordingFactStore()
    provider = StubProvider(age_facts())
    cfg = SimpleNamespace(
        llm=SimpleNamespace(model="fast-model"),
        reasoning=SimpleNamespace(model="reasoning-model"),
    )
    service = SourceFactChainService(cfg, provider=provider)
    adapter = FactChainAdapter(
        service,
        output_root=tmp_path / "runs",
        translation_service=StubTranslationService(),
        fact_store=store,
    )

    state = await adapter.run(parsed_state)

    assert state.fact_chain_status.status == PhaseStatus.COMPLETED
    assert len(store.calls) == 1
    document_id, timeline, conflicts = store.calls[0]
    assert document_id == "doc-1"
    assert timeline.events
    assert all(event.fact_ids for event in timeline.events)


@pytest.mark.asyncio
async def test_adapter_survives_a_failing_timeline_store(parsed_state: PipelineGraphState, tmp_path: Path) -> None:
    age_document(parsed_state)
    store = _RecordingFactStore(broken=True)
    provider = StubProvider(age_facts())
    cfg = SimpleNamespace(
        llm=SimpleNamespace(model="fast-model"),
        reasoning=SimpleNamespace(model="reasoning-model"),
    )
    service = SourceFactChainService(cfg, provider=provider)
    adapter = FactChainAdapter(
        service,
        output_root=tmp_path / "runs",
        translation_service=StubTranslationService(),
        fact_store=store,
    )

    state = await adapter.run(parsed_state)

    assert state.fact_chain_status.status == PhaseStatus.COMPLETED
    assert state.fact_chain_output is not None
    assert Path(state.fact_chain_output.events_path).exists()
