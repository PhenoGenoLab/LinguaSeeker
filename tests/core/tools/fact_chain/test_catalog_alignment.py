"""Registry/catalog contract: every extractable field must map to Phase 4."""

from __future__ import annotations

import pytest

from src.core.config import Settings
from src.core.shared.tools.fact_chain.contracts import (
    ALLOWED_FIELD_IDS,
    ALLOWED_FIELD_IDS_V2,
    FIELD_MODES_V2,
    ChainConfig,
    PresentationMode,
    sha256_text,
)
from src.core.tools.extraction.domain.catalog import (
    FACT_CHAIN_V1_TO_CATALOG_FIELD_ID,
    FACT_CHAIN_V2_TO_CATALOG_FIELD_ID,
    FieldCatalogAlignmentError,
    assert_registry_catalog_alignment,
    get_field_spec,
    missing_catalog_field_mappings,
)
from src.pipeline.skills.extraction.prompts import (
    EXTRACT_PROMPT,
    EXTRACT_PROMPT_VERSION,
    EXTRACT_PROMPT_VERSION_V2,
    EXTRACT_PROMPT_V2,
    PRESENTATION_VERSION,
    PRESENTATION_VERSION_V2,
    current_prompt_versions,
    extraction_prompt_version,
)


def test_every_v2_registry_field_is_mapped_to_a_real_catalog_spec() -> None:
    assert missing_catalog_field_mappings(FIELD_MODES_V2, "v2") == ()

    for field_id, mode in FIELD_MODES_V2.items():
        spec = get_field_spec(field_id, registry_version="v2")
        assert spec.field_id
        assert spec.category_id == spec.field_id.split(".", 1)[0]
        assert f"{field_id} [{mode.value}]" in EXTRACT_PROMPT_V2
        assert spec.field_id in EXTRACT_PROMPT_V2


def test_semantic_aliases_converge_without_changing_existing_catalog_ids() -> None:
    assert FACT_CHAIN_V2_TO_CATALOG_FIELD_ID["B.clinical_symptoms"] == "B.clinical_phenotypes"
    assert FACT_CHAIN_V2_TO_CATALOG_FIELD_ID["B.clinical_signs"] == "B.clinical_phenotypes"
    assert FACT_CHAIN_V2_TO_CATALOG_FIELD_ID["B.laboratory_results"] == "B.biochemical_markers"
    assert FACT_CHAIN_V2_TO_CATALOG_FIELD_ID["B.diagnosis"] == "B.disease_diagnosis"
    assert FACT_CHAIN_V2_TO_CATALOG_FIELD_ID["A.variant_consequence"] == "A.variant_type"

    # Fields without a semantic equivalent were added under their own ids.
    for field_id in (
        "B.age_at_presentation",
        "B.symptom_duration",
        "B.imaging_findings",
        "B.functional_test_results",
        "B.hemodynamic_findings",
        "B.treatment",
        "B.treatment_response",
        "B.followup",
        "B.outcome",
        "A.zygosity",
        "A.acmg_classification",
        "A.acmg_criteria",
    ):
        assert FACT_CHAIN_V2_TO_CATALOG_FIELD_ID[field_id] == field_id
        assert get_field_spec(field_id).field_id == field_id


def test_registry_alignment_guard_detects_a_temporary_unmapped_field(monkeypatch: pytest.MonkeyPatch) -> None:
    temporary = "B.temporary_field_not_in_catalog"
    monkeypatch.setitem(FIELD_MODES_V2, temporary, PresentationMode.PRESENTED)

    assert temporary in missing_catalog_field_mappings(tuple(FIELD_MODES_V2), "v2")
    with pytest.raises(FieldCatalogAlignmentError, match=temporary):
        assert_registry_catalog_alignment(tuple(FIELD_MODES_V2), "v2")


def test_v1_mapping_is_strictly_legacy_and_identity_based() -> None:
    for field_id in ALLOWED_FIELD_IDS:
        spec = get_field_spec(field_id, registry_version="v1")
        assert spec.field_id == field_id
    assert "B.diagnosis" not in FACT_CHAIN_V1_TO_CATALOG_FIELD_ID
    assert missing_catalog_field_mappings(ALLOWED_FIELD_IDS, "v1") == ()


def test_chain_config_v2_defaults_to_the_complete_registry() -> None:
    config = ChainConfig(
        extract_model="fast",
        verify_model="reason",
        translate_model="fast",
        field_registry_version="v2",
    )

    assert config.allowed_field_ids == ALLOWED_FIELD_IDS_V2
    assert len(config.allowed_field_ids) == 23


def test_chain_config_infers_v2_from_extended_allowed_ids() -> None:
    config = ChainConfig(
        extract_model="fast",
        verify_model="reason",
        translate_model="fast",
        allowed_field_ids=ALLOWED_FIELD_IDS_V2,
    )
    assert config.field_registry_version == "v2"


def test_legacy_chain_config_without_registry_remains_v1() -> None:
    config = ChainConfig(
        extract_model="fast",
        verify_model="reason",
        translate_model="fast",
        allowed_field_ids=ALLOWED_FIELD_IDS,
    )
    assert config.field_registry_version == "v1"
    assert config.allowed_field_ids == ALLOWED_FIELD_IDS


def test_application_defaults_to_v2_and_env_can_roll_back(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings.model_fields["fact_chain_field_registry"].default == "v2"
    monkeypatch.setenv("FACT_CHAIN_FIELD_REGISTRY", "v1")
    assert Settings().fact_chain_field_registry == "v1"


def test_prompt_versions_are_content_hashes_and_registry_specific() -> None:
    assert EXTRACT_PROMPT_VERSION == "extract:" + sha256_text(EXTRACT_PROMPT)[:12]
    assert EXTRACT_PROMPT_VERSION_V2 == "extract:" + sha256_text(EXTRACT_PROMPT_V2)[:12]
    assert EXTRACT_PROMPT_VERSION_V2 != EXTRACT_PROMPT_VERSION
    assert extraction_prompt_version("v1") == EXTRACT_PROMPT_VERSION

    v1_versions = current_prompt_versions(field_registry_version="v1")
    v2_versions = current_prompt_versions(field_registry_version="v2")
    assert v1_versions.extract == EXTRACT_PROMPT_VERSION
    assert v1_versions.presentation == PRESENTATION_VERSION
    assert v2_versions.extract == EXTRACT_PROMPT_VERSION_V2
    assert v2_versions.presentation == PRESENTATION_VERSION_V2
    assert v2_versions.presentation != v1_versions.presentation
