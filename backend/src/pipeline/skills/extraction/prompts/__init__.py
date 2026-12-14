"""Prompt identities for the source fact chain.

The v1 prompt remains byte-for-byte compatible with the original skill card.
The v2 card adds a generated registry block so every active field, its
PRESERVED/PRESENTED mode and its Phase 4 target are visible to the model.
Versions are content hashes; persisted runs therefore cannot reuse a prompt
after its field guidance changes.
"""

from __future__ import annotations

from src.core.shared.tools.fact_chain.contracts import (
    FIELD_REGISTRIES,
    PromptVersions,
    canonical_json,
    sha256_text,
)
from src.core.tools.extraction.domain.catalog import (
    assert_registry_catalog_alignment,
    get_field_spec,
)
from src.pipeline.runtime.skill_card import instruction, skill_dir
from src.pipeline.skills.translation.prompts import TRANSLATE_PROMPT, TRANSLATE_PROMPT_VERSION


EXTRACT_PROMPT = instruction(skill_dir(__file__, "..", "extract_skill"))
EXTRACT_PROMPT_V2_CARD = instruction(skill_dir(__file__, "..", "extract_skill_v2"))
VERIFY_PROMPT = instruction(skill_dir(__file__, "..", "verify_skill"))
EXTRACT_PROMPT_VERSION = "extract:" + sha256_text(EXTRACT_PROMPT)[:12]
VERIFY_PROMPT_VERSION = "verify:" + sha256_text(VERIFY_PROMPT)[:12]
PRESENTATION_VERSION = "en-presentation-v1:" + TRANSLATE_PROMPT_VERSION

_SOURCE_FIELD_GUIDANCE: dict[str, str] = {
    "B.age_at_presentation": "Age at this presentation/examination; do not relabel it as age of onset.",
    "B.symptom_duration": "Elapsed symptom duration explicitly tied to the clinical presentation.",
    "B.clinical_symptoms": "Subject-reported symptoms; keep distinct from objective signs when the source distinguishes them.",
    "B.clinical_signs": "Objective examination or observed clinical signs; do not merge separate findings with semicolons.",
    "B.imaging_findings": "One imaging modality and its patient finding per atomic value.",
    "B.laboratory_results": "A laboratory/biochemical marker and its value or result, verbatim.",
    "B.functional_test_results": "A clinical physiological/organ-function test (for example DLCO, SpO2, FEV1 or 6MWD), not a variant assay.",
    "B.hemodynamic_findings": "A patient pressure or hemodynamic measurement, including catheterization values.",
    "B.diagnosis": "An explicitly stated diagnosis or disease identity; do not infer a diagnosis from a gene alone.",
    "B.treatment": "One medication, procedure or management action per atomic value.",
    "B.treatment_response": "Response explicitly attributed to treatment; do not infer response from disease course alone.",
    "B.followup": "An interval follow-up observation or longitudinal status.",
    "B.outcome": "A final/interval clinical outcome such as survival, death, recovery or progression.",
    "A.zygosity": "Explicit allelic state such as heterozygous, homozygous, hemizygous or compound heterozygous; not inheritance or phase by itself.",
    "A.variant_consequence": "Explicit consequence term such as missense, nonsense, frameshift or splice-site; do not infer it from HGVS coordinates.",
    "A.acmg_classification": "Source-stated ACMG/AMP classification for this variant; do not treat it as a ClinVar assertion unless the source is ClinVar.",
    "A.acmg_criteria": "One source-stated ACMG criterion code per atomic value (for example PVS1 or PM2); these are claims, not granted codes.",
}


def _field_registry_block(registry_version: str) -> str:
    """Render every registry id, mode and catalog target for one prompt."""
    registry = FIELD_REGISTRIES[registry_version]
    field_ids = tuple(registry)
    assert_registry_catalog_alignment(field_ids, registry_version)
    lines = [
        "FIELD REGISTRY — use the fact-chain id on the left exactly as written:",
    ]
    for field_id, mode in registry.items():
        spec = get_field_spec(field_id, registry_version=registry_version)
        guidance = _SOURCE_FIELD_GUIDANCE.get(field_id, spec.description)
        lines.append(f"- {field_id} [{mode.value}] -> {spec.field_id}: {guidance}")
    return "\n".join(lines)


EXTRACT_PROMPT_V2 = f"{EXTRACT_PROMPT_V2_CARD}\n\n{_field_registry_block('v2')}"
EXTRACT_PROMPT_VERSION_V2 = "extract:" + sha256_text(EXTRACT_PROMPT_V2)[:12]
PRESENTATION_VERSION_V2 = "en-presentation-v2:" + sha256_text(
    TRANSLATE_PROMPT + canonical_json(FIELD_REGISTRIES["v2"])
)[:12]

_EXTRACT_PROMPTS: dict[str, str] = {
    "v1": EXTRACT_PROMPT,
    "v2": EXTRACT_PROMPT_V2,
}
_EXTRACT_VERSIONS: dict[str, str] = {
    "v1": EXTRACT_PROMPT_VERSION,
    "v2": EXTRACT_PROMPT_VERSION_V2,
}


def extraction_prompt(registry_version: str = "v1") -> str:
    """Return the extraction prompt for exactly one registry version."""
    try:
        return _EXTRACT_PROMPTS[registry_version]
    except KeyError as exc:
        raise ValueError(f"unknown field registry version: {registry_version}") from exc


def extraction_prompt_version(registry_version: str = "v1") -> str:
    """Return the content-derived extraction prompt identity."""
    try:
        return _EXTRACT_VERSIONS[registry_version]
    except KeyError as exc:
        raise ValueError(f"unknown field registry version: {registry_version}") from exc


def presentation_version_for_registry(
    registry_version: str = "v1",
    presentation_version: str | None = None,
) -> str:
    """Keep v1's historical identity and derive a distinct v2 identity."""
    if presentation_version is not None and presentation_version != PRESENTATION_VERSION:
        return presentation_version
    if registry_version == "v1":
        return presentation_version or PRESENTATION_VERSION
    if registry_version == "v2":
        return PRESENTATION_VERSION_V2
    raise ValueError(f"unknown field registry version: {registry_version}")


def current_prompt_versions(
    presentation_version: str = PRESENTATION_VERSION,
    *,
    field_registry_version: str = "v1",
) -> PromptVersions:
    """Return the prompt identities a run must match to be reusable."""
    return PromptVersions(
        extract=extraction_prompt_version(field_registry_version),
        verify=VERIFY_PROMPT_VERSION,
        translate=TRANSLATE_PROMPT_VERSION,
        presentation=presentation_version_for_registry(field_registry_version, presentation_version),
    )


def presented_field_ids(registry_version: str = "v1") -> tuple[str, ...]:
    """Return only fields that require English presentation for a registry."""
    return tuple(
        field_id
        for field_id, mode in FIELD_REGISTRIES[registry_version].items()
        if mode.value == "presented"
    )


PRESENTED_FIELD_IDS: tuple[str, ...] = presented_field_ids("v1")
PRESENTED_FIELD_IDS_V2: tuple[str, ...] = presented_field_ids("v2")

__all__ = [
    "EXTRACT_PROMPT",
    "EXTRACT_PROMPT_V2",
    "EXTRACT_PROMPT_VERSION",
    "EXTRACT_PROMPT_VERSION_V2",
    "PRESENTATION_VERSION",
    "PRESENTATION_VERSION_V2",
    "PRESENTED_FIELD_IDS",
    "PRESENTED_FIELD_IDS_V2",
    "VERIFY_PROMPT",
    "VERIFY_PROMPT_VERSION",
    "current_prompt_versions",
    "extraction_prompt",
    "extraction_prompt_version",
    "presentation_version_for_registry",
    "presented_field_ids",
]
