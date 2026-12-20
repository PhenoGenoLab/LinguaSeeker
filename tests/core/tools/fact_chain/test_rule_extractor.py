"""Rule extractor + runner integration: deterministic facts without the model."""

from __future__ import annotations

import json


from src.core.shared.tools.fact_chain.contracts import (
    ALLOWED_FIELD_IDS,
    ALLOWED_FIELD_IDS_V2,
    ChainConfig,
    DocumentWindow,
    SourceDocument,
    sha256_text,
)
from src.core.shared.tools.fact_chain.core import candidate_to_fact
from src.core.tools.fact_chain.extraction.llm_fallback import LLMFallbackExtractor, merge_candidates
from src.core.tools.fact_chain.extraction.rule_extractor import RuleExtractor, split_sentences
from src.pipeline.runtime.llm import ProviderError
from src.pipeline.skills.extraction.runner import ChainRunner

CASE_TEXT = """Relato de Caso

Paciente do sexo feminino, 48 anos, com diabetes neonatal e hipertensão pulmonar.
Foi identificada a variante NM_000352.6:c.4306C>T em heterozigose no gene ABCC8.
Evoluiu há 5 meses com dispneia progressiva e DLCO de 53%.
Não foi identificada variante no gene EIF2AK4.
"""


def make_document(text: str = CASE_TEXT) -> SourceDocument:
    return SourceDocument(document_id="doc-1", text=text, language="pt", source_hash=sha256_text(text))


def make_windows(document: SourceDocument) -> list[DocumentWindow]:
    return [DocumentWindow(window_id=0, text=document.text, start_offset=0, end_offset=len(document.text))]


def make_config(**overrides: object) -> ChainConfig:
    values: dict[str, object] = {
        "extract_model": "fast-model",
        "verify_model": "reasoning-model",
        "translate_model": "fast-model",
        "window_chars": 4000,
        "window_overlap": 200,
        "max_attempts": 1,
        "field_registry_version": "v2",
        "allowed_field_ids": ALLOWED_FIELD_IDS_V2,
    }
    values.update(overrides)
    return ChainConfig(**values)  # type: ignore[arg-type]


def extract(text: str = CASE_TEXT, allowed: tuple[str, ...] = ALLOWED_FIELD_IDS_V2):
    document = make_document(text)
    windows = make_windows(document)
    extractor = RuleExtractor(allowed_field_ids=allowed)
    return document, windows, extractor.extract(document, windows)


def test_known_facts_are_found_without_a_model() -> None:
    document, windows, result = extract()
    values = {(candidate.field_id, candidate.raw_value) for candidate in result.candidates}

    assert ("A.gene_symbol", "ABCC8") in values
    assert ("A.gene_symbol", "EIF2AK4") in values
    assert ("A.variant_hgvs_c", "c.4306C>T") in values
    assert ("B.age_at_presentation", "48 anos") in values
    assert ("B.symptom_duration", "5 meses") in values
    assert ("B.functional_test_results", "53%") in values
    assert ("A.variant_hgvs_p", "p.Arg1436Trp") not in values  # absent from the text


def test_rule_candidates_satisfy_the_fact_contract() -> None:
    document, windows, result = extract()
    facts = [
        candidate_to_fact(
            candidate.to_candidate_dict(),
            document=document,
            window=windows[0],
            allowed_field_ids=ALLOWED_FIELD_IDS_V2,
            registry_version="v2",
        )
        for candidate in result.candidates
    ]

    assert facts
    for fact in facts:
        assert fact.quote in document.text
        assert fact.value_span is not None
        start, end = fact.value_span
        assert document.text[start:end] == fact.raw_value


def test_v1_registry_keeps_only_the_original_fields() -> None:
    _, _, result = extract(allowed=ALLOWED_FIELD_IDS)
    fields = {candidate.field_id for candidate in result.candidates}

    assert fields == {"A.gene_symbol", "A.variant_hgvs_c", "B.age_of_onset"}


def test_negation_and_subject_scope_reach_the_candidate() -> None:
    document, _, result = extract()
    candidates = {(candidate.field_id, candidate.raw_value): candidate for candidate in result.candidates}

    eif2ak4 = candidates[("A.gene_symbol", "EIF2AK4")]
    assert eif2ak4.polarity == "negative"
    assert eif2ak4.subject_scope == "current_case"
    assert eif2ak4.subject_id == "patient-1"
    assert eif2ak4.subject_status == "known"
    assert candidates[("A.gene_symbol", "ABCC8")].polarity == "positive"


def test_bibliography_window_never_reaches_the_model() -> None:
    text = "Referências\n\n1. Silva A. J Bras Pneumol. 2019;45(3):e20180123.\n"
    document = make_document(text)
    windows = make_windows(document)

    result = RuleExtractor(allowed_field_ids=ALLOWED_FIELD_IDS_V2).extract(document, windows)

    assert result.candidates == ()
    assert result.skipped_windows == (0,)
    assert result.pending_windows == ()


def test_short_circuit_skips_rule_dense_windows_only_when_enabled() -> None:
    document, windows, default_result = extract()
    enabled = RuleExtractor(allowed_field_ids=ALLOWED_FIELD_IDS_V2, short_circuit=True).extract(document, windows)

    assert default_result.pending_windows == (0,)
    assert enabled.skipped_windows == (0,)


def test_rule_only_registry_skips_every_covered_window() -> None:
    document = make_document()
    windows = make_windows(document)
    rule_fields = ("A.gene_symbol", "A.variant_hgvs_c", "A.variant_hgvs_p", "B.age_of_onset")

    result = RuleExtractor(allowed_field_ids=rule_fields).extract(document, windows)

    assert result.pending_windows == ()
    assert result.skipped_windows == (0,)


def test_split_sentences_handles_multilingual_punctuation() -> None:
    sentences = split_sentences("先证者携带BRCA1变异。患者表现为严重肌张力低下。Sem febre. Sem tosse.")

    assert [sentence.text for sentence in sentences] == [
        "先证者携带BRCA1变异。",
        "患者表现为严重肌张力低下。",
        "Sem febre.",
        "Sem tosse.",
    ]


class _RecordingProvider:
    def __init__(self, *, fail: bool = False) -> None:
        self.calls: list[str] = []
        self.fail = fail

    def invoke(self, *, stage: str, model_id: str, prompt: str, payload: str) -> str:
        self.calls.append(stage)
        if self.fail:
            raise ProviderError(f"{stage} unavailable")
        data = json.loads(payload)
        if stage == "extract":
            return json.dumps({"facts": []})
        if stage == "verify":
            return json.dumps(
                {
                    "verdicts": [
                        {"fact_id": item["fact_id"], "label": "supported", "reason": "in window"}
                        for item in data["items"]
                    ]
                }
            )
        return json.dumps({"translations": []})


def test_runner_skips_provider_calls_for_rule_covered_windows() -> None:
    document = make_document()
    provider = _RecordingProvider()
    runner = ChainRunner(
        provider,
        make_config(allowed_field_ids=("A.gene_symbol",)),
        rule_extractor=RuleExtractor(allowed_field_ids=("A.gene_symbol",)),
    )

    run = runner.run(document)

    assert "extract" not in provider.calls
    assert {fact.field_id for fact in run.facts} == {"A.gene_symbol"}
    assert any(event.event == "rule_covered" for event in run.events)


def test_runner_keeps_rule_facts_when_the_provider_fails() -> None:
    document = make_document()
    provider = _RecordingProvider(fail=True)
    runner = ChainRunner(provider, make_config(), rule_extractor=RuleExtractor(allowed_field_ids=ALLOWED_FIELD_IDS_V2))

    run = runner.run(document)

    assert {fact.field_id for fact in run.facts} >= {"A.gene_symbol", "A.variant_hgvs_c"}
    outcomes = {record.stage: record.outcome for record in run.stage_progress}
    assert outcomes["extract"].value == "failure"
    assert run.provider_calls > 0


def test_merge_prefers_rule_evidence_over_a_model_duplicate() -> None:
    _, _, result = extract()
    rule_candidates = [c for c in result.candidates if c.field_id == "A.gene_symbol"]
    llm_candidates = [
        {
            "field_id": "A.gene_symbol",
            "raw_value": "ABCC8",
            "polarity": "positive",
            "subject_status": "unknown",
            "subject_id": None,
            "quote": "no gene ABCC8",
        },
        {
            "field_id": "B.clinical_phenotypes",
            "raw_value": "hipertensão pulmonar",
            "polarity": "positive",
            "subject_status": "unknown",
            "subject_id": None,
            "quote": "hipertensão pulmonar",
        },
    ]

    merged = merge_candidates(rule_candidates, llm_candidates)

    assert [candidate["raw_value"] for candidate in merged].count("ABCC8") == 1
    assert merged[0]["subject_status"] == "known"  # the rule candidate carries the subject
    assert any(candidate["field_id"] == "B.clinical_phenotypes" for candidate in merged)


def test_fallback_only_invokes_pending_windows() -> None:
    document = make_document()
    windows = make_windows(document)
    rule_result = RuleExtractor(allowed_field_ids=ALLOWED_FIELD_IDS_V2, short_circuit=True).extract(document, windows)
    seen: list[int] = []

    def invoke(window: DocumentWindow):
        seen.append(window.window_id)
        return [], None

    result = LLMFallbackExtractor().extract(rule_result, windows, invoke)

    assert seen == []
    assert result.calls == 0
    assert result.candidates == ()


def test_fallback_rejects_malformed_model_candidates_before_the_contract() -> None:
    document = make_document()
    window = make_windows(document)[0]
    rule_result = RuleExtractor(allowed_field_ids=("A.gene_symbol",), short_circuit=True).extract(document, [window])
    fallback = LLMFallbackExtractor()

    def invoke(_window):
        return ([{"field_id": "A.gene_symbol", "raw_value": "ABCC8"}], None)

    result = fallback.extract(rule_result, [window], invoke)

    assert result.calls == 0  # the only window was rule-covered
    assert result.rejected == ()

    pending = RuleExtractor(allowed_field_ids=ALLOWED_FIELD_IDS_V2).extract(document, [window])
    blocked = fallback.extract(pending, [window], invoke)
    assert blocked.rejected
    assert blocked.rejected[0].problems[0].startswith("missing_key")
    assert blocked.candidates_by_window[window.window_id] == ()
