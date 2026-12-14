"""v2 projection: catalog aliases, unresolved visibility and gene grouping."""

from __future__ import annotations

from src.core.shared.tools.fact_chain.contracts import (
    ALLOWED_FIELD_IDS_V2,
    ChainConfig,
    ChainRun,
    Polarity,
    SubjectScope,
    Verification,
    VerificationLabel,
    sha256_text,
)
from src.core.shared.tools.fact_chain.core import candidate_to_fact
from src.core.tools.extraction.contracts import EvidenceStatus
from src.core.tools.extraction.core.normalization import EvidenceItemNormalizer
from src.core.tools.extraction.domain.catalog import get_field_spec
from src.core.tools.extraction.projection import project_dual_result

TEXT = (
    "ABCC8 c.100C>T heterozygous.\n"
    "EIF2AK4 c.200G>A.\n"
    "The patient had dyspnea and a diagnosis of Stickler syndrome. "
    "Laboratory result DLCO 53% was recorded. The missense change was noted.\n"
)


def make_run() -> ChainRun:
    from src.core.shared.tools.fact_chain.contracts import DocumentWindow, SourceDocument

    document = SourceDocument(document_id="doc", text=TEXT, language="en", source_hash=sha256_text(TEXT))
    window = DocumentWindow(window_id=0, text=TEXT, start_offset=0, end_offset=len(TEXT))
    config = ChainConfig(
        extract_model="fast",
        verify_model="reason",
        translate_model="fast",
        field_registry_version="v2",
    )
    sentences = [line for line in TEXT.splitlines() if line]
    additions = [
        ("A.gene_symbol", "ABCC8", sentences[0]),
        ("A.variant_hgvs_c", "c.100C>T", sentences[0]),
        ("A.zygosity", "heterozygous", sentences[0]),
        ("A.gene_symbol", "EIF2AK4", sentences[1]),
        ("A.variant_hgvs_c", "c.200G>A", sentences[1]),
        ("B.clinical_symptoms", "dyspnea", sentences[2]),
        ("B.clinical_signs", "dyspnea", sentences[2]),
        ("B.diagnosis", "Stickler syndrome", sentences[2]),
        ("B.laboratory_results", "DLCO 53%", sentences[2]),
        ("A.variant_consequence", "missense", sentences[2]),
    ]
    facts = []
    for field_id, value, quote in additions:
        facts.append(
            candidate_to_fact(
                {
                    "field_id": field_id,
                    "raw_value": value,
                    "polarity": "positive",
                    "subject_status": "known",
                    "subject_id": "patient-1",
                    "subject_scope": "current_case",
                    "quote": quote,
                },
                document=document,
                window=window,
                allowed_field_ids=ALLOWED_FIELD_IDS_V2,
                registry_version="v2",
            )
        )
    run = ChainRun(
        document_id=document.document_id,
        source_hash=document.source_hash,
        language=document.language,
        config=config,
        facts=facts,
        verifications=[
            Verification(fact_id=fact.fact_id, label=VerificationLabel.SUPPORTED, reason="in window")
            for fact in facts
        ],
    )
    return run


def test_v2_projection_maps_aliases_and_never_crosses_gene_groups() -> None:
    run = make_run()
    result = project_dual_result(run).original_result
    items = result.evidence_items

    for item in items:
        if item.status is not EvidenceStatus.UNRESOLVED:
            assert get_field_spec(item.field_id).field_id == item.field_id

    field_values: dict[str, list[str]] = {}
    for item in items:
        field_values.setdefault(item.field_id, []).append(str(item.value))
    assert field_values["B.disease_diagnosis"] == ["Stickler syndrome"]
    assert len(field_values["B.clinical_phenotypes"]) == 2
    assert field_values["B.biochemical_markers"] == ["DLCO 53%"]
    assert field_values["A.variant_type"] == ["missense"]
    # Generic source consequence is not enough to infer the narrower GDV class.
    assert "A.variant_consequence_class" not in field_values

    chains = {chain.gene_text: chain for chain in result.evidence_chains}
    assert set(chains) == {"ABCC8", "EIF2AK4"}
    assert chains["ABCC8"].variant_text == "c.100C>T"
    assert chains["EIF2AK4"].variant_text == "c.200G>A"
    assert "B.clinical_phenotypes" not in chains["ABCC8"].evidence_field_ids
    assert "B.clinical_phenotypes" in chains["EIF2AK4"].evidence_field_ids
    assert "B.disease_diagnosis" in chains["EIF2AK4"].evidence_field_ids
    assert len(chains["EIF2AK4"].evidence_field_ids) == len(
        set(chains["EIF2AK4"].evidence_field_ids)
    )


def test_unknown_field_is_unresolved_and_survives_normalization() -> None:
    run = make_run()
    template = run.facts[0]
    unknown = template.model_copy(
        update={
            "fact_id": "F-unknown-field",
            "field_id": "B.field_absent_from_catalog",
            "raw_value": "ABCC8",
        }
    )
    run.facts.append(unknown)
    run.verifications.append(
        Verification(fact_id=unknown.fact_id, label=VerificationLabel.SUPPORTED, reason="in window")
    )

    result = project_dual_result(run).original_result
    unresolved = [item for item in result.evidence_items if item.field_id == unknown.field_id]
    assert len(unresolved) == 1
    item = unresolved[0]
    assert item.status == EvidenceStatus.UNRESOLVED
    assert item.category == "unresolved"
    assert item.field_name == "Unresolved Phase 4 catalog field"
    assert "unresolved_field:B.field_absent_from_catalog" in item.notes
    assert not item.category.startswith("B")

    normalized = EvidenceItemNormalizer().normalize_grouped(result.evidence_items)
    retained = [entry for entry in normalized if entry.field_id == unknown.field_id]
    assert len(retained) == 1
    assert retained[0].status == EvidenceStatus.UNRESOLVED
    assert retained[0].group_id == item.group_id


def test_cohort_measurement_is_not_patient_found_evidence() -> None:
    run = make_run()
    template = next(fact for fact in run.facts if fact.field_id == "B.laboratory_results")
    cohort = template.model_copy(
        update={
            "fact_id": "F-cohort-lab",
            "subject": template.subject.model_copy(
                update={"status": "unknown", "subject_id": None, "scope": SubjectScope.COHORT}
            ),
        }
    )
    run.facts.append(cohort)
    run.verifications.append(
        Verification(fact_id=cohort.fact_id, label=VerificationLabel.SUPPORTED, reason="in window")
    )

    result = project_dual_result(run).original_result
    items = [item for item in result.evidence_items if item.field_id == "B.biochemical_markers"]
    assert any(item.status == EvidenceStatus.CONTEXT_CONTAMINATION for item in items)
    assert any("subject_scope=cohort" in item.notes for item in items)


def test_negative_family_fact_is_visible_but_not_found_evidence() -> None:
    run = make_run()
    template = next(fact for fact in run.facts if fact.field_id == "A.zygosity") if any(
        fact.field_id == "A.zygosity" for fact in run.facts
    ) else run.facts[0]
    family = template.model_copy(
        update={
            "fact_id": "F-family-negative",
            "field_id": "A.zygosity",
            "polarity": Polarity.NEGATIVE,
            "subject": template.subject.model_copy(
                update={"status": "unknown", "subject_id": None, "scope": SubjectScope.EXTERNAL_CASE}
            ),
        }
    )
    run.facts.append(family)
    run.verifications.append(
        Verification(fact_id=family.fact_id, label=VerificationLabel.SUPPORTED, reason="in window")
    )

    result = project_dual_result(run).original_result
    items = [item for item in result.evidence_items if item.value == family.raw_value]
    assert any(item.status == EvidenceStatus.CONTEXT_CONTAMINATION for item in items)
    assert any("polarity=negative" in item.notes for item in items)
