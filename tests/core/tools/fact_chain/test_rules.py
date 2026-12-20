"""Rule-level tests: gene, HGVS, numeric, medication, assertion, subject, time."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.core.tools.fact_chain.rules.assertion import detect_assertion
from src.core.tools.fact_chain.rules.gene import (
    build_index,
    builtin_hgnc_index,
    load_hgnc_index,
    match_gene,
)
from src.core.tools.fact_chain.rules.hgvs import extract_hgvs_candidates
from src.core.tools.fact_chain.rules.medication import extract_medications
from src.core.tools.fact_chain.rules.numeric import extract_numeric_facts
from src.core.tools.fact_chain.rules.subject import (
    assign_subject_scope,
    heading_scope,
)
from src.core.tools.fact_chain.rules.temporal import extract_time_expressions
from src.core.shared.tools.fact_chain.contracts import SubjectScope


@pytest.fixture()
def hgnc_tsv(tmp_path: Path) -> Path:
    path = tmp_path / "hgnc_complete_set.tsv"
    path.write_text(
        "hgnc_id\tsymbol\tname\talias_symbol\tprev_symbol\n"
        "HGNC:59\tABCC8\tATP binding cassette subfamily C member 8\tSUR1|\t\n"
        "HGNC:3268\tEIF2AK4\teukaryotic translation initiation factor 2 alpha kinase 4\tGCN2\tKIAA1338\n",
        encoding="utf-8",
    )
    return path


def test_gene_rule_confirms_bootstrap_symbols_and_ignores_acronyms() -> None:
    index = builtin_hgnc_index()
    hits = match_gene("Variante no ABCC8 e no EIF2AK4; DLCO e PCR normais.", index)

    assert [hit.approved_symbol for hit in hits] == ["ABCC8", "EIF2AK4"]
    assert all(hit.hgnc_id is None for hit in hits)  # bootstrap carries no identifiers
    assert hits[0].span == (12, 17)


def test_hgnc_tsv_loader_reads_identifiers_and_aliases(hgnc_tsv: Path) -> None:
    index = load_hgnc_index(hgnc_tsv)

    assert index.lookup("ABCC8") == ("ABCC8", "HGNC:59", "approved")
    assert index.lookup("SUR1") == ("ABCC8", "HGNC:59", "alias")
    assert index.lookup("KIAA1338") == ("EIF2AK4", "HGNC:3268", "alias")
    assert match_gene("SUR1 foi estudado.", index)[0].match_type == "alias"


def test_hgnc_tsv_loader_requires_the_symbol_column(tmp_path: Path) -> None:
    path = tmp_path / "broken.tsv"
    path.write_text("id\tname\nHGNC:59\tABCC8\n", encoding="utf-8")

    with pytest.raises(ValueError, match="symbol"):
        load_hgnc_index(path)


def test_custom_index_keeps_only_aliases_of_known_symbols() -> None:
    index = build_index({"ABCC8": "HGNC:59"}, aliases={"SUR1": "ABCC8", "NOPE": "MISSING"})

    assert index.lookup("SUR1") == ("ABCC8", "HGNC:59", "alias")
    assert index.lookup("NOPE") is None


def test_hgvs_rule_binds_transcript_protein_and_gene() -> None:
    text = "Variante NM_000352.6:c.4306C>T (p.Arg1436Trp) no gene ABCC8."
    candidate = extract_hgvs_candidates(text)[0]

    assert candidate.transcript == "NM_000352.6"
    assert candidate.hgvs_c == "c.4306C>T"
    assert candidate.hgvs_p == "p.Arg1436Trp"
    assert candidate.syntax_valid is True
    assert text[candidate.hgvs_c_span[0] : candidate.hgvs_c_span[1]] == "c.4306C>T"


def test_hgvs_rule_flags_broken_or_truncated_syntax() -> None:
    truncated = extract_hgvs_candidates("Variante c.4306C>X descrita.")[0]
    incomplete = extract_hgvs_candidates("A posição c.4306 foi estudada.")[0]

    assert truncated.syntax_valid is False
    assert incomplete.syntax_valid is False


def test_hgvs_rule_reads_gene_prefixed_expression() -> None:
    candidate = extract_hgvs_candidates("ABCC8:c.4306C>T foi detectada.")[0]

    assert candidate.gene == "ABCC8"
    assert candidate.hgvs_c == "c.4306C>T"


def test_numeric_rule_normalises_ages_durations_and_measurements() -> None:
    text = (
        "Paciente de 48 anos, com dispneia há 5 meses. "
        "Pressão arterial pulmonar de 55 mmHg, DLCO de 53% e SpO2 88%. "
        "Gestante de 32 semanas de gestação."
    )
    facts = [(fact.field_id, fact.normalized_value, fact.unit) for fact in extract_numeric_facts(text)]

    assert ("B.age_at_presentation", 48.0, "a") in facts
    assert ("B.age_at_presentation", 32.0, "wk") in facts
    assert ("B.symptom_duration", 5.0, "mo") in facts
    assert ("B.hemodynamic_findings", 55.0, "mm[Hg]") in facts
    assert ("B.functional_test_results", 53.0, "%") in facts
    assert ("B.functional_test_results", 88.0, "%") in facts


def test_numeric_rule_ignores_numbers_without_a_time_or_unit_word() -> None:
    assert extract_numeric_facts("Foram 3 tentativas e 7 avaliações.") == []


def test_medication_rule_matches_portuguese_inn_forms() -> None:
    names = [hit.name for hit in extract_medications("Iniciou sildenafila, bosentano e warfarina.")]

    assert names == ["sildenafila", "bosentano", "warfarina"]


def test_assertion_negation_uncertainty_and_history() -> None:
    negated = "Não foi identificada variante no gene ABCC8."
    suspected = "Suspeita-se de hipertensão pulmonar."
    historical = "Histórico de trombose prévia."

    assert detect_assertion(negated, (negated.index("ABCC8"), negated.index("ABCC8") + 5)).polarity == "negative"
    assert (
        detect_assertion(suspected, (suspected.index("hipertensão"), suspected.index("hipertensão") + 11)).polarity
        == "uncertain"
    )
    assert (
        detect_assertion(historical, (historical.index("trombose"), historical.index("trombose") + 8)).certainty
        == "historical"
    )


def test_assertion_does_not_fire_on_unrelated_words() -> None:
    sentence = "Gestante de 32 semanas de gestação."

    assert detect_assertion(sentence, (sentence.index("32"), sentence.index("32") + 2)).polarity == "positive"


def test_subject_rule_prefers_markers_then_heading() -> None:
    current = assign_subject_scope("A paciente apresentou dispneia.", "Relato de Caso")
    background = assign_subject_scope("A hipertensão pulmonar é rara.", "Discussão")
    external = assign_subject_scope("Outro paciente descrito na literatura evoluiu mal.", "Relato de Caso")

    assert current.scope is SubjectScope.CURRENT_CASE
    assert current.subject_id == "patient-1"
    assert background.scope is SubjectScope.GENERAL_BACKGROUND
    assert external.scope is SubjectScope.EXTERNAL_CASE
    assert heading_scope("Relato de Caso") is SubjectScope.CURRENT_CASE


def test_temporal_rule_normalises_calendar_and_elapsed_expressions() -> None:
    text = "Internado em março de 2021; piora duas semanas depois; seguimento por 5 meses."
    values = [(match.expression.type, match.expression.value) for match in extract_time_expressions(text)]

    assert ("absolute", "2021-03") in values
    assert ("relative", "P2W") in values
    assert ("duration", "P5M") in values
