"""Typed contracts for the source-grounded fact chain.

The chain is the product cutover of the approved research route
``npj_native_v3.source_fact_chain``:

    source windows -> source fact extraction -> source verification
    -> fact-level English presentation -> bilingual rows

There is exactly one fact set per run. ``SourceFact`` records are the only
facts; verifications and English views reference them by ``fact_id`` and
never create, delete or rewrite a source fact.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
import hashlib
import json
from typing import Annotated, Any, Literal

from google.protobuf import descriptor_pb2, json_format
from google.protobuf.descriptor import FileDescriptor
from phenopackets.schema.v2 import MoleculeContext, Phenopacket
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SkipValidation,
    ValidationInfo,
    field_validator,
    model_validator,
)


class Polarity(str, Enum):
    """Author-stated polarity of a fact."""

    POSITIVE = "positive"
    NEGATIVE = "negative"
    UNCERTAIN = "uncertain"


class SubjectStatus(str, Enum):
    """Whether the fact is attributed to an identifiable subject."""

    KNOWN = "known"
    UNKNOWN = "unknown"


class SubjectScope(str, Enum):
    """Whose clinical reality a fact describes.

    ``CURRENT_CASE`` is the patient described by the case report, ``COHORT`` a
    study population, ``EXTERNAL_CASE`` a cited patient from another report and
    ``GENERAL_BACKGROUND`` disease background prose with no single subject.
    """

    CURRENT_CASE = "current_case"
    COHORT = "cohort"
    EXTERNAL_CASE = "external_case"
    GENERAL_BACKGROUND = "general_background"
    UNKNOWN = "unknown"


class VerificationLabel(str, Enum):
    """Source-window verification outcome for one candidate fact."""

    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNCERTAIN = "uncertain"
    UNVERIFIED = "unverified"


class EnglishStatus(str, Enum):
    """How an English presentation view was produced."""

    TRANSLATED = "translated"
    PASSTHROUGH = "passthrough"
    PRESERVED = "preserved"
    FAILED = "failed"
    MISSING = "missing"


class PresentationMode(str, Enum):
    """Whether a field is kept verbatim or translated for presentation."""

    PRESERVED = "preserved"
    PRESENTED = "presented"


class StageName(str, Enum):
    EXTRACT = "extract"
    VERIFY = "verify"
    TRANSLATE = "translate"


class StageOutcome(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    EMPTY = "empty"


STAGE_NAMES: tuple[StageName, ...] = (StageName.EXTRACT, StageName.VERIFY, StageName.TRANSLATE)

# Product catalog ids are used so the resulting facts feed Phase 4
# standardization without an id translation layer. Gene, variant and age
# strings are preserved verbatim; phenotype and inheritance are translated.
FIELD_MODES: dict[str, PresentationMode] = {
    "A.gene_symbol": PresentationMode.PRESERVED,
    "A.variant_hgvs_c": PresentationMode.PRESERVED,
    "A.variant_hgvs_p": PresentationMode.PRESERVED,
    "B.age_of_onset": PresentationMode.PRESERVED,
    "B.clinical_phenotypes": PresentationMode.PRESENTED,
    "B.mode_of_inheritance_reported": PresentationMode.PRESENTED,
}
ALLOWED_FIELD_IDS: tuple[str, ...] = tuple(FIELD_MODES)

# Registry v2 keeps the six v1 fields and adds the clinical facts the Phase 4
# standardization layer already standardizes (age, duration, symptoms, imaging,
# laboratory, functional, hemodynamic, diagnosis, treatment, follow-up, outcome,
# zygosity, variant consequence, ACMG classification and criteria).
FIELD_MODES_V2: dict[str, PresentationMode] = {
    **FIELD_MODES,
    "B.age_at_presentation": PresentationMode.PRESERVED,
    "B.symptom_duration": PresentationMode.PRESERVED,
    "B.clinical_symptoms": PresentationMode.PRESENTED,
    "B.clinical_signs": PresentationMode.PRESENTED,
    "B.imaging_findings": PresentationMode.PRESENTED,
    "B.laboratory_results": PresentationMode.PRESERVED,
    "B.functional_test_results": PresentationMode.PRESERVED,
    "B.hemodynamic_findings": PresentationMode.PRESERVED,
    "B.diagnosis": PresentationMode.PRESENTED,
    "B.treatment": PresentationMode.PRESENTED,
    "B.treatment_response": PresentationMode.PRESENTED,
    "B.followup": PresentationMode.PRESENTED,
    "B.outcome": PresentationMode.PRESENTED,
    "A.zygosity": PresentationMode.PRESERVED,
    "A.variant_consequence": PresentationMode.PRESERVED,
    "A.acmg_classification": PresentationMode.PRESERVED,
    "A.acmg_criteria": PresentationMode.PRESERVED,
}
ALLOWED_FIELD_IDS_V2: tuple[str, ...] = tuple(FIELD_MODES_V2)
FIELD_REGISTRIES: dict[str, dict[str, PresentationMode]] = {
    "v1": FIELD_MODES,
    "v2": FIELD_MODES_V2,
}
# Application default. ChainConfig itself keeps the v1 wire default so a
# persisted pre-registry JSON document deserializes with its original six
# allowed ids; SourceFactChainService passes this default explicitly.
DEFAULT_FIELD_REGISTRY_VERSION: Literal["v1", "v2"] = "v2"
POLARITIES: frozenset[str] = frozenset(item.value for item in Polarity)
VERIFY_LABELS: frozenset[str] = frozenset(
    {VerificationLabel.SUPPORTED.value, VerificationLabel.UNSUPPORTED.value, VerificationLabel.UNCERTAIN.value}
)
# Only supported facts are promoted into clinical evidence (Phase 4).
EVIDENCE_LABELS: frozenset[str] = frozenset({VerificationLabel.SUPPORTED.value})


class ChainContractError(ValueError):
    """A candidate fact or provider reply breaks a named contract."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


class SourceHashMismatch(Exception):
    """Source bytes do not match the recorded hash; raised before any provider call."""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class Subject(BaseModel):
    """Subject attribution. ``unknown`` never receives an identifier.

    The historical direct-construction invariant also requires unknown ids to
    have unknown scope. Registry v2 validates candidates and deserializes
    facts with ``allow_scoped_unknown`` so a missing patient id can still carry
    an external/cohort/background scope.
    """

    model_config = ConfigDict(frozen=True)

    status: SubjectStatus
    subject_id: str | None = None
    scope: SubjectScope = SubjectScope.UNKNOWN
    basis: Literal["quote", "paragraph_heading", "index_role"] | None = None

    @model_validator(mode="after")
    def validate_subject(self, info: ValidationInfo) -> Subject:
        if self.status == SubjectStatus.KNOWN and not self.subject_id:
            raise ValueError("subject_known_without_id")
        if self.status == SubjectStatus.UNKNOWN:
            if self.subject_id is not None:
                raise ValueError("subject_unknown_with_id")
            allow_scope = bool((info.context or {}).get("allow_scoped_unknown"))
            if self.scope != SubjectScope.UNKNOWN and not allow_scope:
                raise ValueError("subject_unknown_with_scope")
        return self


class SourceDocument(BaseModel):
    """Frozen source text bound to its SHA-256. Every stage sees only this text."""

    model_config = ConfigDict(frozen=True)

    document_id: str
    text: str
    language: str
    source_hash: str


class DocumentWindow(BaseModel):
    """A bounded, non-silent chunk of the source document."""

    model_config = ConfigDict(frozen=True)

    window_id: int
    text: str
    start_offset: int
    end_offset: int

    @property
    def length(self) -> int:
        return self.end_offset - self.start_offset

    @property
    def label(self) -> str:
        return f"w{self.window_id:04d}"


class WindowPlanEntry(BaseModel):
    document_id: str
    window_id: str
    start: int
    end: int


class SourceFact(BaseModel):
    """One immutable source fact with its verbatim quote and document span."""

    model_config = ConfigDict(frozen=True)

    fact_id: str
    document_id: str
    source_hash: str
    field_id: str
    raw_value: str
    polarity: Polarity
    subject: Annotated[Subject, SkipValidation()]
    quote: str
    span_start: int
    span_end: int
    window_id: str
    # Exact span of ``raw_value`` inside the frozen source. ``None`` means the
    # value was not uniquely locatable (whitespace/entity differences) and the
    # quote span remains the only attribution.
    value_span_start: int | None = None
    value_span_end: int | None = None
    offset_unit: str = "unicode_codepoint"

    @field_validator("subject", mode="before")
    @classmethod
    def allow_scoped_unknown_subject_on_read(cls, value: object) -> object:
        """Validate subject once, permitting scoped anonymous subjects on read."""
        if isinstance(value, Subject):
            return value
        if isinstance(value, dict):
            return Subject.model_validate(value, context={"allow_scoped_unknown": True})
        raise ValueError("subject_invalid")

    @property
    def span(self) -> tuple[int, int]:
        return self.span_start, self.span_end

    @property
    def value_span(self) -> tuple[int, int] | None:
        if self.value_span_start is None or self.value_span_end is None:
            return None
        return self.value_span_start, self.value_span_end


class Verification(BaseModel):
    """Source-grounded label for a fact; never rewrites the fact."""

    model_config = ConfigDict(frozen=True)

    fact_id: str
    label: VerificationLabel
    reason: str
    model_id: str | None = None
    prompt_version: str | None = None


class EnglishView(BaseModel):
    """English representation linked to a source fact.

    Polarity and subject are copied from the fact, never taken from the
    translation reply. Only the presented text is produced in English.
    """

    model_config = ConfigDict(frozen=True)

    fact_id: str
    field_id: str
    mode: PresentationMode
    status: EnglishStatus
    english_text: str | None
    polarity: Polarity
    subject: Annotated[Subject, SkipValidation()]
    presentation_version: str | None
    model_id: str | None = None
    error: str | None = None

    @field_validator("subject", mode="before")
    @classmethod
    def validate_source_subject(cls, value: object) -> Subject:
        return SourceFact.allow_scoped_unknown_subject_on_read(value)


class BilingualRow(BaseModel):
    """One display row: source fact + verification + its English views."""

    fact: SourceFact
    verification: Verification | None = None
    english: list[EnglishView] = Field(default_factory=list)


class StageProgress(BaseModel):
    """Per-window, per-stage progress retained for audit and resumability."""

    document_id: str
    window_id: str
    start: int
    end: int
    stage: StageName
    outcome: StageOutcome | None = None
    detail: str = ""


class ChainEvent(BaseModel):
    """Append-only audit event for one chain run."""

    stage: StageName
    event: str
    window_id: str | None = None
    fact_id: str | None = None
    detail: str | None = None


class Rejection(BaseModel):
    """A candidate or reply item refused by a named contract."""

    stage: StageName
    window_id: str | None = None
    reason: str
    detail: str = ""


class ChainConfig(BaseModel):
    """Model ids and windowing parameters for one run."""

    extract_model: str
    verify_model: str
    translate_model: str
    window_chars: int = 4000
    window_overlap: int = 200
    max_attempts: int = 2
    # 0 disables the hard call cap; positive values abort the run when reached.
    max_provider_calls: int = 0
    allowed_field_ids: tuple[str, ...] = ALLOWED_FIELD_IDS
    field_registry_version: Literal["v1", "v2"] = "v1"
    # Skip the model for windows whose fields the rules already cover. Off by
    # default: a mixed registry still expects phenotypes and inheritance from
    # the model, and dropping those is a product decision, not an optimisation.
    rule_short_circuit: bool = False

    @model_validator(mode="before")
    @classmethod
    def default_allowed_fields_for_registry(cls, data: object) -> object:
        """Fill the complete registry only when the caller did not constrain it.

        Older persisted configs contain ``allowed_field_ids`` but no registry
        version. Infer v2 only when every allowed id belongs to v2 and at least
        one is absent from v1; otherwise they remain legacy v1 configs.
        """
        if not isinstance(data, dict):
            return data
        values = dict(data)
        version = values.get("field_registry_version")
        allowed = values.get("allowed_field_ids")
        if version is None and isinstance(allowed, (list, tuple)):
            allowed_ids = tuple(allowed)
            if any(field not in FIELD_MODES for field in allowed_ids) and all(
                field in FIELD_MODES_V2 for field in allowed_ids
            ):
                values["field_registry_version"] = "v2"
        if "allowed_field_ids" not in values and version in FIELD_REGISTRIES:
            values["allowed_field_ids"] = tuple(FIELD_REGISTRIES[version])
        return values

    @model_validator(mode="after")
    def validate_window(self) -> ChainConfig:
        if self.window_chars <= 0:
            raise ValueError("window_chars must be positive")
        if self.window_overlap < 0 or self.window_overlap >= self.window_chars:
            raise ValueError("window_overlap must be >= 0 and < window_chars")
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        registry = FIELD_REGISTRIES[self.field_registry_version]
        unknown = [field for field in self.allowed_field_ids if field not in registry]
        if unknown:
            raise ValueError(f"unknown extraction field ids: {unknown}")
        return self


class PromptVersions(BaseModel):
    """Prompt and presentation identities that produced one chain run."""

    model_config = ConfigDict(frozen=True)

    extract: str
    verify: str
    translate: str
    presentation: str


class ChainRun(BaseModel):
    """Complete, typed result of one chain execution over one document."""

    document_id: str
    source_hash: str
    language: str
    config: ChainConfig
    agent_revision: str | None = None
    # ``None`` means the run predates version tracking and must be rebuilt.
    prompt_versions: PromptVersions | None = None
    windows: list[WindowPlanEntry] = Field(default_factory=list)
    facts: list[SourceFact] = Field(default_factory=list)
    verifications: list[Verification] = Field(default_factory=list)
    english: list[EnglishView] = Field(default_factory=list)
    stage_progress: list[StageProgress] = Field(default_factory=list)
    events: list[ChainEvent] = Field(default_factory=list)
    rejections: list[Rejection] = Field(default_factory=list)
    provider_calls: int = 0

    def verification_for(self, fact_id: str) -> Verification | None:
        for verification in self.verifications:
            if verification.fact_id == fact_id:
                return verification
        return None

    def english_for(self, fact_id: str) -> list[EnglishView]:
        return [view for view in self.english if view.fact_id == fact_id]

    def bilingual_rows(self) -> list[BilingualRow]:
        """Join facts, labels and English views by fact_id, adding no facts."""
        return [
            BilingualRow(
                fact=fact,
                verification=self.verification_for(fact.fact_id),
                english=self.english_for(fact.fact_id),
            )
            for fact in self.facts
        ]

    def event(self, stage: StageName, event: str, **kwargs: object) -> None:
        self.events.append(ChainEvent(stage=stage, event=event, **kwargs))  # type: ignore[arg-type]


# ── GA4GH Phenopacket v2 contract and fact-chain field mappings ───────────

PHENOPACKET_SOURCE = "https://github.com/ga4gh/phenopacket-schema"
PHENOPACKET_SCHEMA_VERSION = "2.0.0"
PHENOPACKET_PACKAGE_VERSION = "2.0.2.post5"
PHENOPACKET_SCHEMA_SHA256 = "23e103c0d8f426b76baa46045b0d0105319f2e8fe3e20ef35757736af149c99c"
PHENOPACKET_TOP_LEVEL_FIELDS: tuple[str, ...] = tuple(field.name for field in Phenopacket.DESCRIPTOR.fields)
PHENOPACKET_TOP_LEVEL_JSON_FIELDS: tuple[str, ...] = tuple(field.json_name for field in Phenopacket.DESCRIPTOR.fields)
PHENOPACKET_ALLOWED_SCHEMA_VERSIONS: tuple[str, ...] = ("2.0", "2.0.0")

JsonSchema = Mapping[str, Any]

_ONTOLOGY_CLASS = "org.phenopackets.schema.v2.core.OntologyClass"
_EXPRESSION = "org.ga4gh.vrsatile.v1.Expression"
_GENE_DESCRIPTOR = "org.ga4gh.vrsatile.v1.GeneDescriptor"
_AGE = "org.phenopackets.schema.v2.core.Age"
_VALUE = "org.phenopackets.schema.v2.core.Value"
_COMPLEX_VALUE = "org.phenopackets.schema.v2.core.ComplexValue"
_TREATMENT = "org.phenopackets.schema.v2.core.Treatment"
_VITAL_STATUS = "org.phenopackets.schema.v2.core.VitalStatus"
_EXTENSION = "org.ga4gh.vrsatile.v1.Extension"

_VARIANT_INTERPRETATION = "interpretations[].diagnosis.genomic_interpretations[].variant_interpretation"
_VARIATION_DESCRIPTOR = _VARIANT_INTERPRETATION + ".variation_descriptor"


@dataclass(frozen=True)
class PhenopacketFieldMapping:
    """One fact-chain field mapped to one standard Phenopacket v2 field."""

    field_id: str
    path: str
    value_type: str
    ontology: str | None = None
    enum_name: str | None = None
    allowed_values: tuple[str, ...] = ()
    expression_syntax: str | None = None
    molecule_context: str | None = None
    extension_name: str | None = None
    notes: str = ""


@dataclass(frozen=True)
class ResolvedPhenopacketPath:
    """Descriptor facts about one resolved Phenopacket field path."""

    path: str
    leaf_field: str
    parent_message: str
    leaf_message: str | None
    leaf_enum: str | None
    enum_values: tuple[str, ...]
    repeated: bool


@dataclass(frozen=True)
class PhenopacketSchemaContract:
    """Pinned GA4GH Phenopacket v2 contract with validated field mappings."""

    version: str
    package_version: str
    source: str
    sha256: str
    json_schema: JsonSchema
    mappings: Mapping[str, PhenopacketFieldMapping]


PHENOPACKET_FIELD_MAPPINGS: dict[str, PhenopacketFieldMapping] = {
    "A.gene_symbol": PhenopacketFieldMapping(
        "A.gene_symbol",
        _VARIATION_DESCRIPTOR + ".gene_context.symbol",
        "gene_symbol",
        ontology="HGNC",
        notes="GeneDescriptor.value_id carries the HGNC CURIE; symbol carries the gene symbol.",
    ),
    "A.variant_hgvs_c": PhenopacketFieldMapping(
        "A.variant_hgvs_c",
        _VARIATION_DESCRIPTOR + ".expressions[].value",
        "expression",
        expression_syntax="hgvs",
        molecule_context="transcript",
        notes="Coding HGVS expression in VariationDescriptor.expressions[] with transcript context.",
    ),
    "A.variant_hgvs_p": PhenopacketFieldMapping(
        "A.variant_hgvs_p",
        _VARIATION_DESCRIPTOR + ".expressions[].value",
        "expression",
        expression_syntax="hgvs",
        molecule_context="protein",
        notes="Protein HGVS expression in VariationDescriptor.expressions[] with protein context.",
    ),
    "B.age_of_onset": PhenopacketFieldMapping(
        "B.age_of_onset",
        "diseases[].onset.age.iso8601duration",
        "iso8601_duration",
        notes="Disease onset encoded as an ISO-8601 duration in TimeElement.age.",
    ),
    "B.clinical_phenotypes": PhenopacketFieldMapping(
        "B.clinical_phenotypes",
        "phenotypic_features[].type",
        "ontology_class",
        ontology="HPO",
    ),
    "B.mode_of_inheritance_reported": PhenopacketFieldMapping(
        "B.mode_of_inheritance_reported",
        "phenotypic_features[].type",
        "ontology_class",
        ontology="HPO",
        notes=(
            "Phenopacket v2 has no dedicated inheritance field; use HPO mode-of-inheritance terms (branch HP:0000005)."
        ),
    ),
    "B.age_at_presentation": PhenopacketFieldMapping(
        "B.age_at_presentation",
        "subject.time_at_last_encounter.age.iso8601duration",
        "iso8601_duration",
        notes="Age at examination maps to Individual.time_at_last_encounter.",
    ),
    "B.symptom_duration": PhenopacketFieldMapping(
        "B.symptom_duration",
        "phenotypic_features[].onset.age.iso8601duration",
        "iso8601_duration",
        notes=(
            "Phenopacket v2 has no standalone symptom duration field; encode the elapsed "
            "duration on the phenotype onset TimeElement."
        ),
    ),
    "B.clinical_symptoms": PhenopacketFieldMapping(
        "B.clinical_symptoms",
        "phenotypic_features[].type",
        "ontology_class",
        ontology="HPO",
        notes="Symptom facet of B.clinical_phenotypes.",
    ),
    "B.clinical_signs": PhenopacketFieldMapping(
        "B.clinical_signs",
        "phenotypic_features[].type",
        "ontology_class",
        ontology="HPO",
        notes="Sign facet of B.clinical_phenotypes.",
    ),
    "B.imaging_findings": PhenopacketFieldMapping(
        "B.imaging_findings",
        "phenotypic_features[].type",
        "ontology_class",
        ontology="HPO",
        notes="Clinical imaging observations map to HPO phenotypic features.",
    ),
    "B.laboratory_results": PhenopacketFieldMapping(
        "B.laboratory_results",
        "measurements[].value",
        "measurement_value",
        ontology="LOINC",
        notes="Measurement.assay uses LOINC; units use UO or NCIT; value uses Value.quantity or Value.ontology_class.",
    ),
    "B.functional_test_results": PhenopacketFieldMapping(
        "B.functional_test_results",
        "measurements[].value",
        "measurement_value",
        ontology="LOINC",
        notes="Assay uses LOINC or CMO; units use UO or NCIT.",
    ),
    "B.hemodynamic_findings": PhenopacketFieldMapping(
        "B.hemodynamic_findings",
        "measurements[].complex_value",
        "measurement_complex_value",
        ontology="CMO",
        notes="Multicomponent hemodynamics map to ComplexValue.typed_quantities with UO/NCIT units.",
    ),
    "B.diagnosis": PhenopacketFieldMapping(
        "B.diagnosis",
        "diseases[].term",
        "ontology_class",
        ontology="MONDO",
    ),
    "B.treatment": PhenopacketFieldMapping(
        "B.treatment",
        "medical_actions[].treatment",
        "medical_action_treatment",
        ontology="DrugCentral",
        notes=(
            "Medication maps to MedicalAction.treatment.agent (DrugCentral/RxNorm/NCIT); "
            "procedures map to MedicalAction.procedure.code (NCIT/UBERON)."
        ),
    ),
    "B.treatment_response": PhenopacketFieldMapping(
        "B.treatment_response",
        "medical_actions[].response_to_treatment",
        "ontology_class",
        ontology="NCIT",
    ),
    "B.followup": PhenopacketFieldMapping(
        "B.followup",
        "phenotypic_features[].type",
        "ontology_class",
        ontology="HPO",
        notes="Phenopacket v2 has no dedicated follow-up field; encode longitudinal findings as HPO phenotypes.",
    ),
    "B.outcome": PhenopacketFieldMapping(
        "B.outcome",
        "subject.vital_status",
        "vital_status",
        notes=(
            "Survival/death maps to VitalStatus; recovery or progression can be recorded on "
            "disease or phenotypic feature resolution."
        ),
    ),
    "A.zygosity": PhenopacketFieldMapping(
        "A.zygosity",
        _VARIATION_DESCRIPTOR + ".allelic_state",
        "ontology_class",
        ontology="GENO",
    ),
    "A.variant_consequence": PhenopacketFieldMapping(
        "A.variant_consequence",
        _VARIATION_DESCRIPTOR + ".structural_type",
        "ontology_class",
        ontology="SO",
        notes="Use Sequence Ontology descendants of SO:0001537.",
    ),
    "A.acmg_classification": PhenopacketFieldMapping(
        "A.acmg_classification",
        _VARIANT_INTERPRETATION + ".acmg_pathogenicity_classification",
        "enum",
        enum_name="AcmgPathogenicityClassification",
        allowed_values=(
            "NOT_PROVIDED",
            "BENIGN",
            "LIKELY_BENIGN",
            "UNCERTAIN_SIGNIFICANCE",
            "LIKELY_PATHOGENIC",
            "PATHOGENIC",
        ),
    ),
    "A.acmg_criteria": PhenopacketFieldMapping(
        "A.acmg_criteria",
        _VARIATION_DESCRIPTOR + ".extensions[]",
        "extension",
        extension_name="acmg_criteria",
        notes=(
            "Phenopacket v2 has no native ACMG criteria field; store one criterion per "
            "VariationDescriptor Extension {name: 'acmg_criteria', value: code}."
        ),
    ),
}


def phenopacket_schema_sha256() -> str:
    """Return the SHA-256 fingerprint of the official v2 protobuf descriptors."""
    seen: set[str] = set()
    files: list[tuple[str, bytes]] = []

    def visit(file_descriptor: FileDescriptor) -> None:
        if file_descriptor.name in seen:
            return
        seen.add(file_descriptor.name)
        for dependency in file_descriptor.dependencies:
            visit(dependency)
        proto = descriptor_pb2.FileDescriptorProto()
        file_descriptor.CopyToProto(proto)
        files.append((file_descriptor.name, proto.SerializeToString(deterministic=True)))

    visit(Phenopacket.DESCRIPTOR.file)
    payload = b"".join(name.encode("utf-8") + b"\0" + blob + b"\0" for name, blob in sorted(files))
    return hashlib.sha256(payload).hexdigest()


def resolve_phenopacket_field_path(path: str) -> ResolvedPhenopacketPath:
    """Resolve one dot-separated Phenopacket path through official descriptors."""
    descriptor = Phenopacket.DESCRIPTOR
    tokens = path.split(".")
    if not path or any(not token for token in tokens):
        raise ValueError(f"invalid Phenopacket path: {path!r}")
    for index, token in enumerate(tokens):
        repeated = token.endswith("[]")
        name = token[:-2] if repeated else token
        field = descriptor.fields_by_name.get(name)
        if field is None:
            raise ValueError(f"unknown Phenopacket field {descriptor.full_name}.{name} in path {path!r}")
        field_repeated = field.is_repeated
        if repeated != field_repeated:
            marker = "[]" if field_repeated else ""
            raise ValueError(f"path {path!r} must write {name}{marker} to match repeated cardinality")
        last = index == len(tokens) - 1
        if field.message_type is not None:
            if last:
                return ResolvedPhenopacketPath(
                    path=path,
                    leaf_field=field.name,
                    parent_message=descriptor.full_name,
                    leaf_message=field.message_type.full_name,
                    leaf_enum=None,
                    enum_values=(),
                    repeated=field_repeated,
                )
            descriptor = field.message_type
            continue
        if field.enum_type is not None:
            if not last:
                raise ValueError(f"path {path!r} continues past enum field {field.name}")
            return ResolvedPhenopacketPath(
                path=path,
                leaf_field=field.name,
                parent_message=descriptor.full_name,
                leaf_message=None,
                leaf_enum=field.enum_type.full_name,
                enum_values=tuple(field.enum_type.values_by_name.keys()),
                repeated=field_repeated,
            )
        if not last:
            raise ValueError(f"path {path!r} continues past scalar field {field.name}")
        return ResolvedPhenopacketPath(
            path=path,
            leaf_field=field.name,
            parent_message=descriptor.full_name,
            leaf_message=None,
            leaf_enum=None,
            enum_values=(),
            repeated=field_repeated,
        )
    raise ValueError(f"could not resolve Phenopacket path: {path!r}")


def _validate_value_type(mapping: PhenopacketFieldMapping, resolved: ResolvedPhenopacketPath) -> None:
    value_type = mapping.value_type
    if value_type == "ontology_class":
        if resolved.leaf_message != _ONTOLOGY_CLASS:
            raise ValueError(f"{mapping.field_id}: ontology_class mapping must end at OntologyClass")
        if not mapping.ontology:
            raise ValueError(f"{mapping.field_id}: ontology_class mapping needs an ontology")
    elif value_type == "gene_symbol":
        if resolved.parent_message != _GENE_DESCRIPTOR or resolved.leaf_field != "symbol":
            raise ValueError(f"{mapping.field_id}: gene_symbol mapping must end at GeneDescriptor.symbol")
        if mapping.ontology != "HGNC":
            raise ValueError(f"{mapping.field_id}: gene_symbol mapping must use HGNC")
    elif value_type == "expression":
        if resolved.parent_message != _EXPRESSION or resolved.leaf_field != "value":
            raise ValueError(f"{mapping.field_id}: expression mapping must end at Expression.value")
        if mapping.expression_syntax != "hgvs":
            raise ValueError(f"{mapping.field_id}: expression mapping must use hgvs syntax")
        try:
            MoleculeContext.Value(mapping.molecule_context or "")
        except ValueError as exc:
            raise ValueError(
                f"{mapping.field_id}: invalid Phenopacket molecule_context {mapping.molecule_context!r}"
            ) from exc
    elif value_type == "iso8601_duration":
        if resolved.parent_message != _AGE or resolved.leaf_field != "iso8601duration":
            raise ValueError(f"{mapping.field_id}: iso8601_duration mapping must end at Age.iso8601duration")
    elif value_type == "enum":
        if resolved.leaf_enum is None:
            raise ValueError(f"{mapping.field_id}: enum mapping must end at an enum field")
        if mapping.enum_name and resolved.leaf_enum.rsplit(".", 1)[-1] != mapping.enum_name:
            raise ValueError(f"{mapping.field_id}: enum field is {resolved.leaf_enum}, expected {mapping.enum_name}")
        if not mapping.allowed_values:
            raise ValueError(f"{mapping.field_id}: enum mapping needs allowed_values")
        missing = [value for value in mapping.allowed_values if value not in resolved.enum_values]
        if missing:
            raise ValueError(f"{mapping.field_id}: enum values not in official schema: {missing}")
    elif value_type == "measurement_value":
        if resolved.leaf_message != _VALUE:
            raise ValueError(f"{mapping.field_id}: measurement_value mapping must end at Value")
    elif value_type == "measurement_complex_value":
        if resolved.leaf_message != _COMPLEX_VALUE:
            raise ValueError(f"{mapping.field_id}: measurement_complex_value mapping must end at ComplexValue")
    elif value_type == "medical_action_treatment":
        if resolved.leaf_message != _TREATMENT:
            raise ValueError(f"{mapping.field_id}: medical_action_treatment mapping must end at Treatment")
    elif value_type == "vital_status":
        if resolved.leaf_message != _VITAL_STATUS:
            raise ValueError(f"{mapping.field_id}: vital_status mapping must end at VitalStatus")
    elif value_type == "extension":
        if resolved.leaf_message != _EXTENSION or not resolved.repeated:
            raise ValueError(f"{mapping.field_id}: extension mapping must end at repeated Extension")
        if not mapping.extension_name:
            raise ValueError(f"{mapping.field_id}: extension mapping needs extension_name")
    else:
        raise ValueError(f"{mapping.field_id}: unknown Phenopacket value_type {value_type!r}")


def validate_phenopacket_field_mappings(mappings: Mapping[str, PhenopacketFieldMapping]) -> None:
    """Validate complete fact-chain coverage and every official descriptor path."""
    expected = set(FIELD_REGISTRIES["v2"])
    actual = set(mappings)
    missing = sorted(expected - actual)
    unknown = sorted(actual - expected)
    if missing or unknown:
        raise ValueError(f"Phenopacket mapping coverage mismatch: missing={missing}, unknown={unknown}")
    for field_id, mapping in mappings.items():
        if mapping.field_id != field_id:
            raise ValueError(f"mapping key {field_id!r} does not match field_id {mapping.field_id!r}")
        resolved = resolve_phenopacket_field_path(mapping.path)
        _validate_value_type(mapping, resolved)


def validate_phenopacket_payload(payload: Mapping[str, object]) -> None:
    """Validate one complete Phenopacket v2 JSON payload against the official schema."""
    allowed = set(PHENOPACKET_TOP_LEVEL_FIELDS) | set(PHENOPACKET_TOP_LEVEL_JSON_FIELDS)
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ChainContractError("phenopacket_schema", f"unknown top-level fields: {', '.join(unknown)}")
    try:
        parsed = json_format.ParseDict(dict(payload), Phenopacket())
    except json_format.ParseError as exc:
        raise ChainContractError("phenopacket_schema", str(exc)) from exc
    if not parsed.id.strip():
        raise ChainContractError("phenopacket_schema", "id is required")
    if not parsed.HasField("meta_data"):
        raise ChainContractError("phenopacket_schema", "metaData is required")
    schema_version = parsed.meta_data.phenopacket_schema_version
    if schema_version not in PHENOPACKET_ALLOWED_SCHEMA_VERSIONS:
        raise ChainContractError("phenopacket_schema", f"unsupported phenopacketSchemaVersion: {schema_version!r}")


def _phenopacket_contract() -> PhenopacketSchemaContract:
    validate_phenopacket_field_mappings(PHENOPACKET_FIELD_MAPPINGS)
    json_schema: JsonSchema = {
        "title": "GA4GH Phenopacket Schema v2 contract",
        "x-source": PHENOPACKET_SOURCE,
        "x-schema-version": PHENOPACKET_SCHEMA_VERSION,
        "x-package-version": PHENOPACKET_PACKAGE_VERSION,
        "x-field-mappings": {
            field_id: {
                "path": mapping.path,
                "value_type": mapping.value_type,
                "ontology": mapping.ontology,
                "enum_name": mapping.enum_name,
                "allowed_values": list(mapping.allowed_values),
                "expression_syntax": mapping.expression_syntax,
                "molecule_context": mapping.molecule_context,
                "extension_name": mapping.extension_name,
                "notes": mapping.notes,
            }
            for field_id, mapping in PHENOPACKET_FIELD_MAPPINGS.items()
        },
    }
    return PhenopacketSchemaContract(
        version=PHENOPACKET_SCHEMA_VERSION,
        package_version=PHENOPACKET_PACKAGE_VERSION,
        source=PHENOPACKET_SOURCE,
        sha256=phenopacket_schema_sha256(),
        json_schema=json_schema,
        mappings=PHENOPACKET_FIELD_MAPPINGS,
    )


PHENOPACKET_CONTRACT = _phenopacket_contract()


# ── Unified schema contract registry ────────────────────────────────────────


class ExtractedFact(BaseModel):
    """One extraction candidate; the schema is the agent's structured output."""

    model_config = ConfigDict(extra="forbid")

    field_id: str
    raw_value: str
    polarity: str
    subject_status: str
    subject_id: str | None
    quote: str


class ExtractReply(BaseModel):
    """Structured reply the extract agent must produce."""

    model_config = ConfigDict(extra="forbid")

    facts: list[ExtractedFact]


class Verdict(BaseModel):
    """One verification label. The schema is the agent's structured output."""

    model_config = ConfigDict(extra="forbid")

    fact_id: str
    label: str
    reason: str


class VerifyReply(BaseModel):
    """Structured reply the verify agent must produce."""

    model_config = ConfigDict(extra="forbid")

    verdicts: list[Verdict]


class TranslationItem(BaseModel):
    """One presentation-field translation. Not a new fact."""

    model_config = ConfigDict(extra="forbid")

    fact_id: str
    english_text: str


class TranslateReply(BaseModel):
    """Structured reply the translate agent must produce."""

    model_config = ConfigDict(extra="forbid")

    translations: list[TranslationItem]


STAGE_SCHEMA_VERSIONS: dict[str, str] = {
    "extract": "v1",
    "verify": "v1",
    "translate": "v1",
}


@dataclass(frozen=True)
class StageSchemaContract:
    """One stage's structured reply schema, versioned and hashed."""

    stage: str
    version: str
    model: type[BaseModel]
    json_schema: JsonSchema
    sha256: str


@dataclass(frozen=True)
class FieldRegistryContract:
    """One field registry version, exposed as a JSON Schema string enum."""

    version: str
    fields: Mapping[str, PresentationMode]
    json_schema: JsonSchema
    sha256: str


FactChainSchemaContract = StageSchemaContract | FieldRegistryContract | PhenopacketSchemaContract

_STAGE_REPLY_MODELS: dict[str, type[BaseModel]] = {
    "extract": ExtractReply,
    "verify": VerifyReply,
    "translate": TranslateReply,
}


def _contract_hash(schema: JsonSchema) -> str:
    return sha256_text(canonical_json(schema))


def _stage_schema_contract(stage: str, model: type[BaseModel]) -> StageSchemaContract:
    schema = model.model_json_schema()
    return StageSchemaContract(
        stage=stage,
        version=STAGE_SCHEMA_VERSIONS[stage],
        model=model,
        json_schema=schema,
        sha256=_contract_hash(schema),
    )


def _field_registry_contract(version: str, fields: Mapping[str, PresentationMode]) -> FieldRegistryContract:
    schema: JsonSchema = {
        "title": f"FactChainFieldRegistry_{version}",
        "type": "string",
        "enum": list(fields),
        "x-presentation-modes": {field_id: mode.value for field_id, mode in fields.items()},
    }
    return FieldRegistryContract(
        version=version,
        fields=dict(fields),
        json_schema=schema,
        sha256=_contract_hash(schema),
    )


STAGE_SCHEMA_CONTRACTS: dict[str, StageSchemaContract] = {
    stage: _stage_schema_contract(stage, model) for stage, model in _STAGE_REPLY_MODELS.items()
}
FIELD_REGISTRY_CONTRACTS: dict[str, FieldRegistryContract] = {
    version: _field_registry_contract(version, fields) for version, fields in FIELD_REGISTRIES.items()
}
SCHEMA_CONTRACTS: dict[str, FactChainSchemaContract] = {
    **{f"stage:{stage}": contract for stage, contract in STAGE_SCHEMA_CONTRACTS.items()},
    **{f"field_registry:{version}": contract for version, contract in FIELD_REGISTRY_CONTRACTS.items()},
    "phenopacket:v2": PHENOPACKET_CONTRACT,
}
