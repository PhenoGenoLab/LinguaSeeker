"""Unified schema contract registry and GA4GH Phenopacket v2 alignment."""

from __future__ import annotations

from dataclasses import replace
from importlib.metadata import version
import json
import re

from google.protobuf import json_format
import pytest

from src.core.shared.tools.fact_chain.contracts import (
    FIELD_REGISTRIES,
    PHENOPACKET_CONTRACT,
    PHENOPACKET_ALLOWED_SCHEMA_VERSIONS,
    PHENOPACKET_FIELD_MAPPINGS,
    PHENOPACKET_PACKAGE_VERSION,
    PHENOPACKET_SCHEMA_SHA256,
    PHENOPACKET_SCHEMA_VERSION,
    PHENOPACKET_SOURCE,
    PHENOPACKET_TOP_LEVEL_FIELDS,
    PHENOPACKET_TOP_LEVEL_JSON_FIELDS,
    FIELD_REGISTRY_CONTRACTS,
    SCHEMA_CONTRACTS,
    STAGE_SCHEMA_CONTRACTS,
    STAGE_SCHEMA_VERSIONS,
    canonical_json,
    phenopacket_schema_sha256,
    resolve_phenopacket_field_path,
    sha256_text,
    validate_phenopacket_field_mappings,
    validate_phenopacket_payload,
)
from src.pipeline.skills.extraction.extract import ExtractReply
from src.pipeline.skills.extraction.verify import VerifyReply
from src.pipeline.skills.translation.skill import TranslateReply


def test_registry_exposes_versioned_hashed_contracts() -> None:
    assert set(STAGE_SCHEMA_CONTRACTS) == set(STAGE_SCHEMA_VERSIONS) == {"extract", "verify", "translate"}
    assert set(FIELD_REGISTRY_CONTRACTS) == {"v1", "v2"}
    assert set(SCHEMA_CONTRACTS) == {
        "stage:extract",
        "stage:verify",
        "stage:translate",
        "field_registry:v1",
        "field_registry:v2",
        "phenopacket:v2",
    }
    for contract in SCHEMA_CONTRACTS.values():
        assert contract.version
        assert len(contract.sha256) == 64
        assert contract.json_schema


def test_stage_contracts_reuse_the_skill_reply_models_and_hash_their_json_schema() -> None:
    expected_models = {
        "extract": ExtractReply,
        "verify": VerifyReply,
        "translate": TranslateReply,
    }
    for stage, model in expected_models.items():
        contract = STAGE_SCHEMA_CONTRACTS[stage]
        assert contract.model is model
        assert contract.version == STAGE_SCHEMA_VERSIONS[stage]
        assert contract.json_schema == model.model_json_schema()
        assert contract.sha256 == sha256_text(canonical_json(contract.json_schema))


def test_field_registry_contracts_match_the_registry_data() -> None:
    for version_key, contract in FIELD_REGISTRY_CONTRACTS.items():
        registry = FIELD_REGISTRIES[version_key]
        assert contract.version == version_key
        assert dict(contract.fields) == registry
        assert contract.json_schema["enum"] == list(registry)
        assert contract.json_schema["x-presentation-modes"] == {
            field_id: mode.value for field_id, mode in registry.items()
        }
        assert contract.sha256 == sha256_text(canonical_json(contract.json_schema))


def test_stage_reply_models_validate_minimal_payloads() -> None:
    extracted = ExtractReply.model_validate(
        {
            "facts": [
                {
                    "field_id": "A.gene_symbol",
                    "raw_value": "BRCA1",
                    "polarity": "positive",
                    "subject_status": "unknown",
                    "subject_id": None,
                    "quote": "BRCA1 was detected.",
                }
            ]
        }
    )
    verified = VerifyReply.model_validate({"verdicts": [{"fact_id": "f1", "label": "supported", "reason": "quoted"}]})
    translated = TranslateReply.model_validate({"translations": [{"fact_id": "f1", "english_text": "hypotonia"}]})
    assert extracted.facts[0].field_id == "A.gene_symbol"
    assert verified.verdicts[0].label == "supported"
    assert translated.translations[0].english_text == "hypotonia"


def test_phenopacket_contract_pins_the_official_v2_schema() -> None:
    assert version("phenopackets") == PHENOPACKET_PACKAGE_VERSION
    contract = PHENOPACKET_CONTRACT
    assert contract is SCHEMA_CONTRACTS["phenopacket:v2"]
    assert contract.version == PHENOPACKET_SCHEMA_VERSION == "2.0.0"
    assert contract.package_version == PHENOPACKET_PACKAGE_VERSION
    assert contract.source == PHENOPACKET_SOURCE
    assert contract.sha256 == PHENOPACKET_SCHEMA_SHA256 == phenopacket_schema_sha256()
    assert contract.mappings is PHENOPACKET_FIELD_MAPPINGS
    assert contract.json_schema["x-schema-version"] == PHENOPACKET_SCHEMA_VERSION
    assert contract.json_schema["x-package-version"] == PHENOPACKET_PACKAGE_VERSION
    assert set(contract.json_schema["x-field-mappings"]) == set(PHENOPACKET_FIELD_MAPPINGS)


def test_every_fact_chain_field_maps_to_a_valid_phenopacket_path() -> None:
    validate_phenopacket_field_mappings(PHENOPACKET_FIELD_MAPPINGS)
    assert set(PHENOPACKET_FIELD_MAPPINGS) == set(FIELD_REGISTRIES["v2"])
    assert set(FIELD_REGISTRIES["v1"]) <= set(PHENOPACKET_FIELD_MAPPINGS)
    for mapping in PHENOPACKET_FIELD_MAPPINGS.values():
        resolved = resolve_phenopacket_field_path(mapping.path)
        assert resolved.path == mapping.path

    gene = PHENOPACKET_FIELD_MAPPINGS["A.gene_symbol"]
    assert gene.path.endswith(".gene_context.symbol")
    assert gene.ontology == "HGNC"
    assert PHENOPACKET_FIELD_MAPPINGS["A.variant_hgvs_c"].molecule_context == "transcript"
    assert PHENOPACKET_FIELD_MAPPINGS["A.variant_hgvs_p"].molecule_context == "protein"
    assert PHENOPACKET_FIELD_MAPPINGS["B.diagnosis"].path == "diseases[].term"
    assert PHENOPACKET_FIELD_MAPPINGS["B.diagnosis"].ontology == "MONDO"
    assert PHENOPACKET_FIELD_MAPPINGS["B.clinical_phenotypes"].ontology == "HPO"
    assert PHENOPACKET_FIELD_MAPPINGS["A.zygosity"].ontology == "GENO"
    assert PHENOPACKET_FIELD_MAPPINGS["A.variant_consequence"].ontology == "SO"
    acmg = PHENOPACKET_FIELD_MAPPINGS["A.acmg_classification"]
    assert acmg.allowed_values == (
        "NOT_PROVIDED",
        "BENIGN",
        "LIKELY_BENIGN",
        "UNCERTAIN_SIGNIFICANCE",
        "LIKELY_PATHOGENIC",
        "PATHOGENIC",
    )
    assert PHENOPACKET_FIELD_MAPPINGS["A.acmg_criteria"].path.endswith(".extensions[]")
    assert PHENOPACKET_FIELD_MAPPINGS["A.acmg_criteria"].extension_name == "acmg_criteria"


def test_top_level_fields_match_the_official_phenopacket_v2_schema() -> None:
    from phenopackets.schema.v2 import Phenopacket

    official_fields = tuple(field.name for field in Phenopacket.DESCRIPTOR.fields)
    assert PHENOPACKET_TOP_LEVEL_FIELDS == official_fields
    assert PHENOPACKET_TOP_LEVEL_FIELDS == (
        "id",
        "subject",
        "phenotypic_features",
        "measurements",
        "biosamples",
        "interpretations",
        "diseases",
        "medical_actions",
        "files",
        "meta_data",
    )
    assert PHENOPACKET_TOP_LEVEL_JSON_FIELDS == (
        "id",
        "subject",
        "phenotypicFeatures",
        "measurements",
        "biosamples",
        "interpretations",
        "diseases",
        "medicalActions",
        "files",
        "metaData",
    )
    assert PHENOPACKET_ALLOWED_SCHEMA_VERSIONS == ("2.0", "2.0.0")
    for mapping in PHENOPACKET_FIELD_MAPPINGS.values():
        root = mapping.path.split(".", 1)[0].removesuffix("[]")
        assert root in PHENOPACKET_TOP_LEVEL_FIELDS


def test_top_level_payload_validator_enforces_official_v2_fields() -> None:
    minimal = {"id": "pp-1", "metaData": {"phenopacketSchemaVersion": "2.0.0"}}
    assert validate_phenopacket_payload(minimal) is None
    assert validate_phenopacket_payload({"id": "pp-1", "meta_data": {"phenopacketSchemaVersion": "2.0"}}) is None

    with pytest.raises(ValueError, match="unknown top-level fields: unknownTop"):
        validate_phenopacket_payload({**minimal, "unknownTop": 1})
    with pytest.raises(ValueError, match="id is required"):
        validate_phenopacket_payload({"metaData": {"phenopacketSchemaVersion": "2.0.0"}})
    with pytest.raises(ValueError, match="metaData is required"):
        validate_phenopacket_payload({"id": "pp-1"})
    with pytest.raises(ValueError, match="unsupported phenopacketSchemaVersion"):
        validate_phenopacket_payload({"id": "pp-1", "metaData": {"phenopacketSchemaVersion": "1.0.0"}})
    with pytest.raises(ValueError, match="Failed to parse metaData"):
        validate_phenopacket_payload({"id": "pp-1", "metaData": {"phenopacketSchemaVersion": 2}})
    with pytest.raises(ValueError, match="BAD_ENUM"):
        validate_phenopacket_payload(
            {
                "id": "pp-1",
                "metaData": {"phenopacketSchemaVersion": "2.0.0"},
                "interpretations": [{"progressStatus": "BAD_ENUM"}],
            }
        )


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("", "invalid Phenopacket path"),
        ("measurements[].unknown", "unknown Phenopacket field"),
        ("phenotypic_features.type", re.escape("must write phenotypic_features[]")),
        ("subject[]", "must write subject to match repeated cardinality"),
        ("id.extra", "continues past scalar field"),
        ("interpretations[].progress_status.extra", "continues past enum field"),
    ],
)
def test_resolver_rejects_malformed_phenopacket_paths(path: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        resolve_phenopacket_field_path(path)


@pytest.mark.parametrize(
    ("field_id", "overrides", "message"),
    [
        ("A.gene_symbol", {"value_type": "bogus"}, "unknown Phenopacket value_type"),
        ("A.gene_symbol", {"ontology": "MONDO"}, "gene_symbol mapping must use HGNC"),
        ("A.gene_symbol", {"path": "phenotypic_features[].type"}, "must end at GeneDescriptor.symbol"),
        ("B.clinical_phenotypes", {"ontology": None}, "ontology_class mapping needs an ontology"),
        ("B.clinical_phenotypes", {"path": "id"}, "must end at OntologyClass"),
        ("A.variant_hgvs_c", {"molecule_context": "invalid"}, "invalid Phenopacket molecule_context"),
        ("A.variant_hgvs_c", {"expression_syntax": "spdi"}, "must use hgvs syntax"),
        ("A.variant_hgvs_c", {"path": "phenotypic_features[].type"}, "must end at Expression.value"),
        ("B.age_of_onset", {"path": "diseases[].term"}, "must end at Age.iso8601duration"),
        ("B.laboratory_results", {"path": "diseases[].term"}, "must end at Value"),
        ("B.hemodynamic_findings", {"path": "diseases[].term"}, "must end at ComplexValue"),
        ("B.treatment", {"path": "diseases[].term"}, "must end at Treatment"),
        ("B.outcome", {"path": "diseases[].term"}, "must end at VitalStatus"),
        ("A.acmg_classification", {"path": "diseases[].term"}, "must end at an enum field"),
        ("A.acmg_classification", {"allowed_values": ()}, "enum mapping needs allowed_values"),
        ("A.acmg_classification", {"allowed_values": ("BOGUS",)}, "enum values not in official schema"),
        ("A.acmg_classification", {"enum_name": "Wrong"}, "expected Wrong"),
        ("A.acmg_criteria", {"path": "diseases[].term"}, "must end at repeated Extension"),
        ("A.acmg_criteria", {"extension_name": None}, "extension mapping needs extension_name"),
    ],
)
def test_mapping_validation_rejects_invalid_targets(
    field_id: str,
    overrides: dict[str, object],
    message: str,
) -> None:
    mappings = dict(PHENOPACKET_FIELD_MAPPINGS)
    mappings[field_id] = replace(PHENOPACKET_FIELD_MAPPINGS[field_id], **overrides)
    with pytest.raises(ValueError, match=message):
        validate_phenopacket_field_mappings(mappings)


def test_mapping_validation_rejects_incomplete_coverage_and_key_mismatch() -> None:
    mappings = dict(PHENOPACKET_FIELD_MAPPINGS)
    mappings.pop("A.gene_symbol")
    with pytest.raises(ValueError, match="missing=\\['A.gene_symbol'\\]"):
        validate_phenopacket_field_mappings(mappings)

    mappings = dict(PHENOPACKET_FIELD_MAPPINGS)
    extra = replace(PHENOPACKET_FIELD_MAPPINGS["A.gene_symbol"], field_id="X.extra")
    mappings["X.extra"] = extra
    with pytest.raises(ValueError, match="unknown=\\['X.extra'\\]"):
        validate_phenopacket_field_mappings(mappings)

    mappings = dict(PHENOPACKET_FIELD_MAPPINGS)
    mappings["A.gene_symbol"] = replace(PHENOPACKET_FIELD_MAPPINGS["A.gene_symbol"], field_id="A.other")
    with pytest.raises(ValueError, match="does not match field_id"):
        validate_phenopacket_field_mappings(mappings)


def test_official_proto_accepts_phenopacket_paths_used_by_the_mapping() -> None:
    from phenopackets.schema.v2 import Phenopacket

    payload = {
        "id": "ppa-1",
        "subject": {
            "id": "patient-1",
            "timeAtLastEncounter": {"age": {"iso8601duration": "P48Y"}},
            "vitalStatus": {"status": "ALIVE"},
        },
        "phenotypicFeatures": [
            {
                "type": {"id": "HP:0001252", "label": "Hypotonia"},
                "onset": {"age": {"iso8601duration": "P5M"}},
            }
        ],
        "biosamples": [
            {
                "id": "sample-1",
                "individualId": "patient-1",
                "sampledTissue": {"id": "UBERON:0003403", "label": "skin of forearm"},
            }
        ],
        "measurements": [
            {
                "assay": {"id": "LOINC:26515-7", "label": "Platelets [#/volume] in Blood"},
                "value": {
                    "quantity": {
                        "unit": {"id": "UO:0000316", "label": "cells per microliter"},
                        "value": 24000.0,
                    }
                },
            },
            {
                "assay": {"id": "CMO:0000003", "label": "blood pressure measurement"},
                "complexValue": {
                    "typedQuantities": [
                        {
                            "type": {"id": "NCIT:C25298", "label": "Systolic Blood Pressure"},
                            "quantity": {
                                "unit": {"id": "NCIT:C49670", "label": "Millimeter of Mercury"},
                                "value": 125.0,
                            },
                        }
                    ]
                },
            },
        ],
        "diseases": [
            {
                "term": {"id": "MONDO:0000001", "label": "disease"},
                "onset": {"age": {"iso8601duration": "P1Y"}},
            }
        ],
        "medicalActions": [
            {
                "treatment": {"agent": {"id": "DrugCentral:1610", "label": "losartan"}},
                "responseToTreatment": {"id": "NCIT:C25251", "label": "Improved"},
            }
        ],
        "interpretations": [
            {
                "id": "interp-1",
                "progressStatus": "SOLVED",
                "diagnosis": {
                    "disease": {"id": "MONDO:0000001", "label": "disease"},
                    "genomicInterpretations": [
                        {
                            "subjectOrBiosampleId": "patient-1",
                            "interpretationStatus": "CAUSATIVE",
                            "variantInterpretation": {
                                "acmgPathogenicityClassification": "PATHOGENIC",
                                "variationDescriptor": {
                                    "id": "variant-1",
                                    "geneContext": {"valueId": "HGNC:1100", "symbol": "BRCA1"},
                                    "expressions": [{"syntax": "hgvs", "value": "NM_007294.4:c.68_69del"}],
                                    "moleculeContext": "transcript",
                                    "allelicState": {"id": "GENO:0000135", "label": "heterozygous"},
                                    "structuralType": {"id": "SO:0001587", "label": "stop_gained"},
                                    "extensions": [{"name": "acmg_criteria", "value": "PVS1"}],
                                },
                            },
                        }
                    ],
                },
            }
        ],
        "files": [
            {
                "uri": "file://data/example.vcf",
                "individualToFileIdentifiers": {"patient-1": "sample-1"},
                "fileAttributes": {"genomeAssembly": "GRCh38"},
            }
        ],
        "metaData": {
            "created": "2026-12-24T00:00:00Z",
            "createdBy": "agent",
            "resources": [
                {
                    "id": "hp",
                    "name": "Human Phenotype Ontology",
                    "namespacePrefix": "HP",
                    "iriPrefix": "http://purl.obolibrary.org/obo/HP_",
                }
            ],
            "phenopacketSchemaVersion": PHENOPACKET_SCHEMA_VERSION,
        },
    }
    validate_phenopacket_payload(payload)
    parsed = json_format.Parse(json.dumps(payload), Phenopacket())
    variant = parsed.interpretations[0].diagnosis.genomic_interpretations[0].variant_interpretation
    descriptor = variant.variation_descriptor
    assert parsed.subject.time_at_last_encounter.age.iso8601duration == "P48Y"
    assert parsed.subject.vital_status.status == 1  # ALIVE
    assert parsed.phenotypic_features[0].type.id == "HP:0001252"
    assert parsed.biosamples[0].sampled_tissue.id == "UBERON:0003403"
    assert parsed.measurements[0].assay.id == "LOINC:26515-7"
    assert parsed.measurements[1].complex_value.typed_quantities[0].quantity.value == 125.0
    assert parsed.diseases[0].term.id == "MONDO:0000001"
    assert parsed.medical_actions[0].response_to_treatment.id == "NCIT:C25251"
    assert variant.acmg_pathogenicity_classification == 5  # PATHOGENIC
    assert descriptor.gene_context.symbol == "BRCA1"
    assert descriptor.expressions[0].value == "NM_007294.4:c.68_69del"
    assert descriptor.allelic_state.id == "GENO:0000135"
    assert descriptor.structural_type.id == "SO:0001587"
    assert descriptor.extensions[0].name == "acmg_criteria"
    assert parsed.files[0].uri == "file://data/example.vcf"
    assert parsed.meta_data.phenopacket_schema_version == "2.0.0"
