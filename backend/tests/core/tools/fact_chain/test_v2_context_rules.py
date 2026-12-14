"""Bilingual v2 context rules, verbatim values and negation/family safeguards."""

from __future__ import annotations

from src.core.shared.tools.fact_chain.contracts import (
    ALLOWED_FIELD_IDS,
    ALLOWED_FIELD_IDS_V2,
    DocumentWindow,
    SourceDocument,
    sha256_text,
)
from src.core.shared.tools.fact_chain.core import candidate_to_fact
from src.core.tools.fact_chain.extraction.rule_extractor import RuleExtractor
from src.core.tools.fact_chain.rules.numeric import extract_numeric_facts

ENGLISH = (
    "The patient was diagnosed with Stickler syndrome. "
    "She was heterozygous for the missense variant and was classified as likely pathogenic. "
    "The ACMG criteria included PVS1 and PM2."
)
CHINESE = (
    "患儿被诊断为马方综合征，携带复合杂合错义突变。"
    "依据ACMG分类为可能致病，证据包括PVS1和PM2。"
)
NEGATED_ENGLISH = (
    "No heterozygous variant was identified. "
    "Her father was heterozygous for the same missense variant but was unaffected. "
    "The variant was not classified as pathogenic, and PVS1 was not met."
)
NEGATED_CHINESE = (
    "未见杂合变异。其母亲为纯合子。"
    "该变异不符合致病分类，PVS1不满足。"
)


def extract(text: str, allowed: tuple[str, ...] = ALLOWED_FIELD_IDS_V2):
    document = SourceDocument(document_id="doc", text=text, language="en", source_hash=sha256_text(text))
    window = DocumentWindow(window_id=0, text=text, start_offset=0, end_offset=len(text))
    extractor = RuleExtractor(allowed_field_ids=allowed, field_registry_version="v2")
    result = extractor.extract(document, [window])
    return document, window, result


def test_english_rules_cover_all_required_new_fields() -> None:
    document, window, result = extract(ENGLISH)
    values = {(candidate.field_id, candidate.raw_value) for candidate in result.candidates}

    assert ("B.diagnosis", "Stickler syndrome") in values
    assert ("A.zygosity", "heterozygous") in values
    assert ("A.variant_consequence", "missense") in values
    assert ("A.acmg_classification", "likely pathogenic") in values
    assert ("A.acmg_criteria", "PVS1") in values
    assert ("A.acmg_criteria", "PM2") in values

    for candidate in result.candidates:
        assert candidate.raw_value in candidate.quote
        assert candidate.span is not None
        start, end = candidate.span
        assert document.text[start:end] == candidate.raw_value
        assert 0 <= start < end <= len(window.text)


def test_chinese_rules_cover_all_required_new_fields() -> None:
    document, _, result = extract(CHINESE)
    values = {(candidate.field_id, candidate.raw_value) for candidate in result.candidates}

    assert ("B.diagnosis", "马方综合征") in values
    assert ("A.zygosity", "复合杂合") in values
    assert ("A.variant_consequence", "错义突变") in values
    assert ("A.acmg_classification", "可能致病") in values
    assert ("A.acmg_criteria", "PVS1") in values
    assert ("A.acmg_criteria", "PM2") in values

    for candidate in result.candidates:
        assert candidate.raw_value in candidate.quote
        assert candidate.span is not None
        start, end = candidate.span
        assert document.text[start:end] == candidate.raw_value


def test_english_negation_and_family_history_are_not_current_case_positive() -> None:
    _, _, result = extract(NEGATED_ENGLISH)
    by_value = {(candidate.field_id, candidate.raw_value): candidate for candidate in result.candidates}

    zygosities = [
        candidate
        for candidate in result.candidates
        if candidate.field_id == "A.zygosity" and candidate.raw_value == "heterozygous"
    ]
    assert any(candidate.polarity == "negative" for candidate in zygosities)
    father_zygosity = [candidate for candidate in zygosities if candidate.subject_scope == "external_case"]
    assert father_zygosity
    assert all(candidate.subject_id is None for candidate in father_zygosity)
    assert by_value[("A.acmg_classification", "pathogenic")].polarity == "negative"
    assert by_value[("A.acmg_criteria", "PVS1")].polarity == "negative"
    assert not any(
        candidate.polarity == "positive"
        and candidate.subject_scope in {"current_case", "unknown"}
        and candidate.rule_id in {"zygosity", "acmg_classification", "acmg_criteria"}
        for candidate in result.candidates
    )


def test_chinese_negation_and_family_history_are_not_current_case_positive() -> None:
    _, _, result = extract(NEGATED_CHINESE)

    assert any(
        candidate.field_id == "A.zygosity"
        and candidate.raw_value == "杂合"
        and candidate.polarity == "negative"
        for candidate in result.candidates
    )
    assert any(candidate.subject_scope == "external_case" for candidate in result.candidates)
    assert all(
        candidate.polarity != "positive"
        for candidate in result.candidates
        if candidate.rule_id in {"acmg_classification", "acmg_criteria"}
    )


def test_acmg_classification_value_hedges_are_not_sentence_uncertainty() -> None:
    text = "We selected variants classified as likely pathogenic (class IV), pathogenic (class V), or benign."
    _, _, result = extract(text)
    classifications = [candidate for candidate in result.candidates if candidate.rule_id == "acmg_classification"]

    assert {candidate.raw_value.lower() for candidate in classifications} >= {
        "likely pathogenic",
        "pathogenic",
        "benign",
    }
    assert all(candidate.polarity == "positive" for candidate in classifications)


def test_chinese_diagnosis_joins_wrapped_disease_name_and_rejects_method_headings() -> None:
    wrapped = "综合以上资料，患儿确诊为非典型溶血尿毒\n综合征（aHUS）。"
    _, _, result = extract(wrapped)
    diagnoses = [candidate for candidate in result.candidates if candidate.field_id == "B.diagnosis"]
    assert len(diagnoses) == 1
    assert "非典型溶血尿毒" in diagnoses[0].raw_value
    assert "综合征" in diagnoses[0].raw_value

    method_text = (
        "2 诊断思维：首先与血友病鉴别。\n"
        "诊断标准：符合以下条件。\n"
        "确诊依据：包括临床表现和基因检测。\n"
        "鉴别诊断：需排除其他出血性疾病。"
    )
    _, _, method_result = extract(method_text)
    assert [c for c in method_result.candidates if c.field_id == "B.diagnosis"] == []

    variant_only = "该患儿确诊为α1 抗胰蛋白酶Pittsburgh 突变。"
    _, _, variant_result = extract(variant_only)
    assert [c for c in variant_result.candidates if c.field_id == "B.diagnosis"] == []


def test_chinese_age_and_lab_values_are_verbatim_and_do_not_crash_on_thousands_spaces() -> None:
    text = (
        "患儿男，8岁。血红蛋白67.0 g/L，血小板计数11.0×109/L，"
        "血清肌酐238.1 μmmol/L，乳酸脱氢酶3 427 U/L。"
        "PT (s) 17.3；APTT (s) >150；TT (s) 71.0。"
    )
    document, _, result = extract(text)
    values = {(candidate.field_id, candidate.raw_value) for candidate in result.candidates}

    assert ("B.age_at_presentation", "8岁") in values
    assert ("B.laboratory_results", "67.0 g/L") in values
    assert ("B.laboratory_results", "11.0×109/L") in values
    assert ("B.laboratory_results", "238.1 μmmol/L") in values
    assert ("B.laboratory_results", "3 427 U/L") in values
    assert any(field == "B.laboratory_results" and "PT (s) 17.3" in raw for field, raw in values)
    assert any(field == "B.laboratory_results" and "APTT (s) >150" in raw for field, raw in values)

    for candidate in result.candidates:
        assert document.text[candidate.span[0] : candidate.span[1]] == candidate.raw_value


def test_english_generic_percentages_operational_days_and_technical_years_are_skipped() -> None:
    text = (
        "The variant accounted for 27% of cases and 42% of total costs. "
        "MiSeq required 252 days, while Sanger sequencing was used for 30 years. "
        "For more than 10 years, molecular diagnostic tests have been available."
    )
    _, _, result = extract(text)
    values = {(candidate.field_id, candidate.raw_value) for candidate in result.candidates}

    assert not any(field == "B.laboratory_results" and raw in {"27%", "42%"} for field, raw in values)
    assert not any(field == "B.symptom_duration" and raw in {"252 days", "30 years", "10 years"} for field, raw in values)
    assert not any(field == "B.age_at_presentation" and raw in {"30 years", "10 years"} for field, raw in values)


def test_english_consequence_never_contains_a_cross_line_newline_value() -> None:
    text = "Nine patients had missense, splice\nsite, and frameshift variants."
    _, _, result = extract(text)
    consequences = [candidate for candidate in result.candidates if candidate.field_id == "A.variant_consequence"]

    assert consequences
    assert all("\n" not in candidate.raw_value and "\r" not in candidate.raw_value for candidate in consequences)
    assert all(not candidate.raw_value.lower().startswith("splice") for candidate in consequences)


def test_english_seizure_event_age_is_not_relabelled_as_presentation_age() -> None:
    text = "At the age of 2 years, she experienced a single febrile seizure."
    _, _, result = extract(text)
    assert [candidate for candidate in result.candidates if candidate.field_id == "B.age_at_presentation"] == []


def test_chinese_age_rule_skips_onset_followup_bone_age_and_reference_ranges() -> None:
    text = (
        "患儿2岁时出现反复出血。目前随访至4岁，复查显示骨龄为3岁。"
        "文献报道20岁以下人群亦可发病。"
    )
    _, _, result = extract(text)
    ages = [candidate for candidate in result.candidates if candidate.field_id == "B.age_at_presentation"]
    assert ages == []


def test_chinese_age_context_does_not_leak_from_previous_sentence() -> None:
    text = "首次就诊时年龄为48岁。另一处记录为52岁。"
    _, _, result = extract(text)
    ages = [candidate for candidate in result.candidates if candidate.field_id == "B.age_at_presentation"]
    assert [(candidate.raw_value, candidate.subject_scope) for candidate in ages] == [("48岁", "unknown")]


def test_reference_title_diagnosis_is_filtered_by_chinese_bibliography_heading() -> None:
    text = "［参考文献］\n1. Differential diagnosis of Leigh syndrome[J]. J Pediatr. 2020."
    _, _, result = extract(text)
    assert [candidate for candidate in result.candidates if candidate.field_id == "B.diagnosis"] == []


def test_discussion_cited_patient_is_background_even_when_sentence_says_患儿() -> None:
    text = (
        "3 讨论\n在1998年Martin等报道了1例FMPP的患儿，"
        "其在35岁时被诊断为睾丸精原细胞瘤。"
    )
    _, _, result = extract(text)
    diagnoses = [candidate for candidate in result.candidates if candidate.field_id == "B.diagnosis"]
    assert len(diagnoses) == 1
    assert diagnoses[0].subject_scope == "general_background"
    assert diagnoses[0].subject_id is None


def test_supplement_names_inside_a_disease_name_are_not_treatments() -> None:
    text = "诊断：生物素- 硫胺素反应性基底节病（BTBGD）。随后给予生物素、硫胺素治疗。"
    _, _, result = extract(text)
    treatments = [candidate for candidate in result.candidates if candidate.field_id == "B.treatment"]

    assert [candidate.raw_value for candidate in treatments] == ["生物素", "硫胺素"]


def test_cohort_statistics_are_not_current_case_consequences() -> None:
    chinese = "共有24个患者行基因测序，其中错义突变3例，移码突变5例。"
    _, _, zh_result = extract(chinese)
    consequences = [c for c in zh_result.candidates if c.field_id == "A.variant_consequence"]
    assert consequences
    assert all(c.subject_scope == "cohort" and c.subject_id is None for c in consequences)

    english = "Sequencing was performed in 24 patients, revealing missense mutations in 3 cases."
    _, _, en_result = extract(english)
    en_consequences = [c for c in en_result.candidates if c.field_id == "A.variant_consequence"]
    assert en_consequences
    assert all(c.subject_scope == "cohort" for c in en_consequences)


def test_likely_pathogenic_hedge_does_not_make_zygosity_or_consequence_uncertain() -> None:
    text = "A novel likely pathogenic heterozygous missense variant was identified."
    _, _, result = extract(text)
    relevant = [c for c in result.candidates if c.field_id in {"A.zygosity", "A.variant_consequence"}]
    assert {c.polarity for c in relevant} == {"positive"}


def test_insulin_like_growth_factor_is_not_insulin_treatment() -> None:
    text = "Insulin-like growth factor 1 concentration was measured."
    _, _, result = extract(text)
    assert [c for c in result.candidates if c.field_id == "B.treatment"] == []


def test_acmg_code_is_not_negated_by_a_distant_unrelated_clause() -> None:
    text = "父母外周血中未检出该变异，提示为新发变异（PS2）。"
    _, _, result = extract(text)
    ps2 = [c for c in result.candidates if c.field_id == "A.acmg_criteria" and c.raw_value == "PS2"]
    assert len(ps2) == 1
    assert ps2[0].polarity == "positive"


def test_possible_pathogenic_classification_does_not_make_criteria_uncertain() -> None:
    text = "ACMG分类为可能致病，证据包括PVS1和PM2。"
    _, _, result = extract(text)
    criteria = [c for c in result.candidates if c.field_id == "A.acmg_criteria"]
    assert {c.raw_value for c in criteria} == {"PVS1", "PM2"}
    assert all(c.polarity == "positive" for c in criteria)


def test_diagnosis_does_not_swallow_trailing_was_made_or_together_with_proband() -> None:
    text = "An initial clinical diagnosis of Kallmann syndrome was made."
    _, _, result = extract(text)
    diagnoses = [c for c in result.candidates if c.field_id == "B.diagnosis"]
    assert diagnoses
    assert all("was made" not in c.raw_value for c in diagnoses)


def test_v1_registry_never_emits_the_new_rule_fields() -> None:
    _, _, result = extract(ENGLISH, allowed=ALLOWED_FIELD_IDS)
    fields = {candidate.field_id for candidate in result.candidates}

    assert fields.isdisjoint(
        {
            "A.zygosity",
            "A.variant_consequence",
            "A.acmg_classification",
            "A.acmg_criteria",
            "B.diagnosis",
        }
    )


def test_v2_numeric_guards_reject_thresholds_operational_durations_and_bare_percentages() -> None:
    text = (
        "Patients older than 50 years were enrolled. "
        "For the past 30 years, Sanger sequencing has been used. "
        "Treatment was delayed for 3 months after diagnosis. "
        "The variant occurred in 22% of cases. "
        "Serum creatinine was 1.2 mg/dL and cough persisted for 5 months."
    )
    facts = extract_numeric_facts(text, clinical_context=True)
    values = {(fact.field_id, fact.raw_value) for fact in facts}

    assert ("B.age_at_presentation", "50 years") not in values
    assert ("B.age_at_presentation", "30 years") not in values
    assert ("B.symptom_duration", "3 months") not in values
    assert ("B.laboratory_results", "22%") not in values
    assert ("B.laboratory_results", "1.2 mg/dL") in values
    assert ("B.symptom_duration", "5 months") in values


def test_v2_repeated_short_quote_is_expanded_instead_of_rejected() -> None:
    text = "BRCA2. First unique context.\nBRCA2. Second unique context."
    document, window, result = extract(text)
    gene_candidates = [candidate for candidate in result.candidates if candidate.raw_value == "BRCA2"]

    assert len(gene_candidates) == 2
    for candidate in gene_candidates:
        fact = candidate_to_fact(
            candidate.to_candidate_dict(),
            document=document,
            window=window,
            allowed_field_ids=ALLOWED_FIELD_IDS_V2,
            registry_version="v2",
        )
        assert fact.raw_value == "BRCA2"
        assert fact.quote in text


def test_chinese_zygosity_matches_immediately_after_hgvs_nucleotide() -> None:
    text = "患儿携带ABCC8基因c.4306C>T杂合错义变异，ACMG分类为可能致病。"
    _, _, result = extract(text)
    zygosity = [c.raw_value for c in result.candidates if c.field_id == "A.zygosity"]
    assert "杂合" in zygosity


def test_narrative_rules_extract_chinese_imaging_and_followup_in_v2() -> None:
    text = "头颅MRI示双侧基底节异常高信号。随访6个月后患儿病情平稳，未见新病变。"
    _, _, result = extract(text)
    fields = {c.field_id for c in result.candidates}
    assert "B.imaging_findings" in fields
    assert {"B.followup", "B.treatment_response"} & fields
