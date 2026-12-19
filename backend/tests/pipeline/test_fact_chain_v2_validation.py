"""Run-scoped extraction whitelist, rejection visibility and v2 presentation."""

from __future__ import annotations

import inspect
import json

import pytest

from src.core.shared.tools.fact_chain.contracts import (
    ChainConfig,
    DocumentWindow,
    EnglishStatus,
    PresentationMode,
    SourceDocument,
    StageName,
    sha256_text,
)
from src.core.shared.tools.fact_chain.core import candidate_to_fact
from src.core.tools.fact_chain.extraction.rule_extractor import RuleExtractor
from src.pipeline.skills.extraction.prompts import EXTRACT_PROMPT_V2, EXTRACT_PROMPT_VERSION_V2
from src.pipeline.skills.extraction.runner import ChainRunner

TEXT = "The patient was diagnosed with Stickler syndrome and was heterozygous."
QUOTE = "The patient was diagnosed with Stickler syndrome and was heterozygous."


def document() -> SourceDocument:
    return SourceDocument(document_id="doc", text=TEXT, language="pt", source_hash=sha256_text(TEXT))


def config(registry: str) -> ChainConfig:
    return ChainConfig(
        extract_model="fast",
        verify_model="reason",
        translate_model="fast",
        field_registry_version=registry,  # type: ignore[arg-type]
        max_attempts=1,
    )


class FakeProvider:
    def __init__(self, extract_facts: list[dict[str, object]] | None = None) -> None:
        self.extract_facts = extract_facts or []
        self.extract_prompts: list[str] = []

    def invoke(self, *, stage: str, model_id: str, prompt: str, payload: str) -> str:
        data = json.loads(payload)
        if stage == "extract":
            self.extract_prompts.append(prompt)
            return json.dumps({"facts": self.extract_facts})
        if stage == "verify":
            return json.dumps(
                {
                    "verdicts": [
                        {"fact_id": item["fact_id"], "label": "supported", "reason": "in window"}
                        for item in data["items"]
                    ]
                }
            )
        return json.dumps(
            {
                "translations": [
                    {"fact_id": item["fact_id"], "english_text": "translated clinical text"} for item in data["items"]
                ]
            }
        )


def diagnosis_candidate(field_id: str = "B.diagnosis") -> dict[str, object]:
    return {
        "field_id": field_id,
        "raw_value": "Stickler syndrome",
        "polarity": "positive",
        "subject_status": "known",
        "subject_id": "patient-1",
        "subject_scope": "current_case",
        "quote": QUOTE,
    }


@pytest.mark.parametrize(
    ("registry", "expected_reason"),
    [("v1", "unknown_field"), ("v2", None)],
)
def test_unknown_field_is_rejected_against_this_run_registry(registry: str, expected_reason: str | None) -> None:
    provider = FakeProvider([diagnosis_candidate()])
    runner = ChainRunner(provider, config(registry))
    run = runner.run(document())

    if expected_reason is None:
        assert [fact.field_id for fact in run.facts] == ["B.diagnosis"]
        assert run.rejections == []
    else:
        assert run.facts == []
        assert len(run.rejections) == 1
        rejection = run.rejections[0]
        assert rejection.stage == StageName.EXTRACT
        assert rejection.reason == expected_reason
        assert "B.diagnosis" in rejection.detail
        assert any(event.event == "rejected" for event in run.events)


def test_unknown_model_field_is_recorded_not_raised_or_dropped() -> None:
    provider = FakeProvider([diagnosis_candidate("B.not_in_any_registry")])
    run = ChainRunner(provider, config("v2")).run(document())

    assert run.facts == []
    assert run.rejections[0].reason == "unknown_field"
    assert "B.not_in_any_registry" in run.rejections[0].detail


def test_candidate_validator_uses_only_the_supplied_run_whitelist() -> None:
    source = document()
    window = DocumentWindow(window_id=0, text=TEXT, start_offset=0, end_offset=len(TEXT))
    candidate = diagnosis_candidate("B.custom_run_field")
    candidate["quote"] = "The patient was diagnosed with Stickler syndrome"
    candidate["raw_value"] = "Stickler syndrome"

    fact = candidate_to_fact(
        candidate,
        document=source,
        window=window,
        allowed_field_ids=("B.custom_run_field",),
        registry_version="v2",
    )
    assert fact.field_id == "B.custom_run_field"


def test_candidate_validator_has_no_global_registry_or_whitelist_default() -> None:
    parameters = inspect.signature(candidate_to_fact).parameters
    assert parameters["allowed_field_ids"].default is inspect.Parameter.empty
    assert parameters["registry_version"].default is inspect.Parameter.empty


def test_v2_prompt_is_sent_and_versioned_by_content() -> None:
    provider = FakeProvider()
    run = ChainRunner(provider, config("v2")).run(document())

    assert provider.extract_prompts == [EXTRACT_PROMPT_V2]
    assert run.prompt_versions is not None
    assert run.prompt_versions.extract == EXTRACT_PROMPT_VERSION_V2
    assert "A.acmg_criteria [preserved]" in EXTRACT_PROMPT_V2
    assert "B.clinical_symptoms [presented]" in EXTRACT_PROMPT_V2


@pytest.mark.parametrize(
    ("prefix", "expected"),
    [
        ("Patient 2", "patient-2"),
        ("Caso clínico 2", "patient-2"),
        ("症例２", "patient-2"),
        ("患者2", "patient-2"),
        ("家系4", "family-4"),
        ("Cohorte 3", "cohort-3"),
        ("II-3", "pedigree-II-3"),
        ("患者65岁", None),
        ("家系 5 代 91 人中", None),
        ("患者 17 例", None),
        ("患者2及3", None),
        ("Paciente 5 años", None),
        ("患者1的母亲", None),
        ("Patient 1 and Patient 2", None),
        ("The patient", None),
        ("先证者", "index-case"),
        ("発端者", "index-case"),
        ("Nuestro paciente", "index-case"),
        ("先证者的母亲", None),
        ("2例中该患者", None),
        ("Cohort 3 and patient 2", None),
    ],
)
def test_v2_subject_comes_from_quote_not_window(prefix, expected):
    from src.core.tools.extraction.projection import project_dual_result

    text = prefix + " had Stickler syndrome."
    doc = SourceDocument(document_id="d", language="en", text=text, source_hash=sha256_text(text))
    candidate = diagnosis_candidate()
    candidate.update(quote=text, subject_id="w0000")
    run = ChainRunner(FakeProvider([candidate]), config("v2")).run(doc)
    assert run.facts[0].subject.subject_id == expected
    assert run.english[0].subject == run.facts[0].subject
    restored = type(run).model_validate_json(run.model_dump_json())
    assert restored.english[0].subject == run.facts[0].subject
    result = project_dual_result(run)
    item = result.original_result.evidence_items[0]
    assert item.source is not None and item.source.subject_id == expected and item.source.context_ref == "w0000"
    assert item.source.model_dump(mode="json")["subject_id"] == expected


@pytest.mark.parametrize(
    ("separator", "expected"), [(" ", "patient-3"), ("\n\n", None), ("\f", None), (" Patient 4 was admitted. ", None)]
)
def test_heading_never_crosses_case_boundaries(separator, expected):
    text = "Caso 3: varón." + separator + QUOTE
    doc = SourceDocument(document_id="d", language="es", text=text, source_hash=sha256_text(text))
    run = ChainRunner(FakeProvider([diagnosis_candidate()]), config("v2")).run(doc)
    assert run.facts[0].subject.subject_id == expected
    assert run.facts[0].subject.basis == ("paragraph_heading" if expected else None)


def test_nearest_new_case_heading_replaces_previous_patient():
    text = "Caso 1: mujer.\nCaso 2: varón. " + QUOTE
    doc = SourceDocument(document_id="d", language="es", text=text, source_hash=sha256_text(text))
    run = ChainRunner(FakeProvider([diagnosis_candidate()]), config("v2")).run(doc)
    assert run.facts[0].subject.subject_id == "patient-2"
    assert run.facts[0].subject.basis == "paragraph_heading"


def test_v2_different_patients_survive_candidate_deduplication():
    texts = ["Patient 1 had Stickler syndrome.", "Paciente 2 had Stickler syndrome."]
    text = " ".join(texts)
    doc = SourceDocument(document_id="d", language="en", text=text, source_hash=sha256_text(text))
    run = ChainRunner(FakeProvider([dict(diagnosis_candidate(), quote=q) for q in texts]), config("v2")).run(doc)
    assert {f.subject.subject_id for f in run.facts} == {"patient-1", "patient-2"}


def test_v2_translation_uses_registry_modes_without_key_error() -> None:
    provider = FakeProvider()
    chain_config = config("v2")
    runner = ChainRunner(
        provider,
        chain_config,
        rule_extractor=RuleExtractor(
            allowed_field_ids=chain_config.allowed_field_ids,
            field_registry_version="v2",
        ),
    )
    run = runner.run(document())

    views = {view.field_id: view for view in run.english}
    assert views["A.zygosity"].mode == PresentationMode.PRESERVED
    assert views["A.zygosity"].status == EnglishStatus.PRESERVED
    assert views["A.zygosity"].english_text == "heterozygous"
    assert views["B.diagnosis"].mode == PresentationMode.PRESENTED
    assert views["B.diagnosis"].status == EnglishStatus.TRANSLATED
    assert views["B.diagnosis"].english_text == "translated clinical text"
