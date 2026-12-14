"""Offline v1/v2 fact-chain comparison over local PDF or text samples.

The extract provider is deterministic and returns no model candidates; all
facts therefore come from the rule path. Verification is the existing fake
"supported in window" provider and translation never calls a remote model for
English text. This isolates registry/catalog/rule differences without network
access.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any

import pymupdf

from src.core.shared.tools.fact_chain.contracts import SourceDocument, sha256_text
from src.core.tools.extraction.contracts import EvidenceStatus
from src.core.tools.extraction.domain.catalog import get_field_spec, missing_catalog_field_mappings
from src.core.tools.extraction.projection import project_dual_result, supported_facts
from src.pipeline.skills.extraction.service import SourceFactChainService

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_SAMPLES = _REPO_ROOT / "samples"


@dataclass(frozen=True)
class RejectionReport:
    window_id: str | None
    reason: str
    detail: str


@dataclass(frozen=True)
class FactExample:
    field_id: str
    catalog_field_id: str
    value: str
    polarity: str
    subject_scope: str
    quote: str


@dataclass
class RegistryDocumentReport:
    document_id: str
    registry: str
    language: str
    characters: int
    windows: int
    provider_calls: int
    fact_count: int
    supported_count: int
    source_field_counts: dict[str, int] = field(default_factory=dict)
    catalog_found_counts: dict[str, int] = field(default_factory=dict)
    evidence_status_counts: dict[str, int] = field(default_factory=dict)
    rejection_counts: dict[str, int] = field(default_factory=dict)
    rejections: list[RejectionReport] = field(default_factory=list)
    unresolved_fields: list[str] = field(default_factory=list)
    non_catalog_chain_fields: list[str] = field(default_factory=list)
    examples: list[FactExample] = field(default_factory=list)


@dataclass
class DocumentComparison:
    document_id: str
    v1_fact_count: int
    v2_fact_count: int
    v1_catalog_found: list[str]
    v2_catalog_found: list[str]
    v2_added_catalog_fields: list[str]
    v1_only_catalog_fields: list[str]
    v1_rejection_counts: dict[str, int]
    v2_rejection_counts: dict[str, int]


class EmptyExtractProvider:
    """Fake provider: no LLM facts; every returned fact is supported."""

    def invoke(self, *, stage: str, model_id: str, prompt: str, payload: str) -> str:
        data = json.loads(payload)
        if stage == "extract":
            return json.dumps({"facts": []})
        if stage == "verify":
            return json.dumps(
                {
                    "verdicts": [
                        {"fact_id": item["fact_id"], "label": "supported", "reason": "offline fake verification"}
                        for item in data["items"]
                    ]
                }
            )
        return json.dumps(
            {
                "translations": [
                    {"fact_id": item["fact_id"], "english_text": item["raw_value"]}
                    for item in data["items"]
                ]
            }
        )


class _MemoryReceipt:
    accepted = True
    detail = "offline no-op"


class _NoopMemory:
    def auto_memory(self, *, session_id: str, text: str) -> _MemoryReceipt:
        return _MemoryReceipt()


def _settings(registry: str) -> SimpleNamespace:
    return SimpleNamespace(
        llm=SimpleNamespace(model="offline-fast"),
        reasoning=SimpleNamespace(model="offline-reason"),
        fact_chain_field_registry=registry,
        fact_chain_rule_short_circuit=False,
    )


def _read_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        with pymupdf.open(path) as document:
            return "\n\n".join(page.get_text("text") for page in document)
    return path.read_text(encoding="utf-8", errors="replace")


def _detect_language(text: str) -> str:
    cjk = len(re.findall(r"[一-鿿]", text[:20_000]))
    if cjk > 100:
        return "zh"
    sample = text[:20_000].lower()
    if "paciente" in sample and any(token in sample for token in ("não", "foi", "diagnosticado", "evoluiu")):
        return "pt"
    if "paciente" in sample and any(token in sample for token in ("el paciente", "la paciente", "diagnosticado")):
        return "es"
    return "en"


def _counts(values: list[str]) -> dict[str, int]:
    return dict(sorted(Counter(values).items()))


def _run_registry(path: Path, text: str, registry: str, example_limit: int = 3) -> RegistryDocumentReport:
    language = _detect_language(text)
    source = SourceDocument(
        document_id=path.stem,
        text=text,
        language=language,
        source_hash=sha256_text(text),
    )
    service = SourceFactChainService(
        _settings(registry),
        provider=EmptyExtractProvider(),  # type: ignore[arg-type]
        memory=_NoopMemory(),  # type: ignore[arg-type]
    )
    run = service.run(source)
    projection = project_dual_result(run)
    original = projection.original_result
    supported = supported_facts(run)

    source_counts = _counts([fact.field_id for fact in run.facts])
    status_counts = _counts([item.status.value for item in original.evidence_items])
    catalog_found = _counts(
        [item.field_id for item in original.evidence_items if item.status == EvidenceStatus.FOUND]
    )
    rejection_counts = _counts([rejection.reason for rejection in run.rejections])
    unresolved = sorted(
        {
            item.field_id
            for item in original.evidence_items
            if item.status == EvidenceStatus.UNRESOLVED
        }
        | set(missing_catalog_field_mappings((fact.field_id for fact in run.facts), registry))
    )
    chain_fields = sorted(
        {field_id for chain in original.evidence_chains for field_id in chain.evidence_field_ids}
    )
    non_catalog_chain_fields = [field_id for field_id in chain_fields if field_id in unresolved]

    examples: list[FactExample] = []
    seen_fields: Counter[str] = Counter()
    for fact in supported:
        if seen_fields[fact.field_id] >= example_limit:
            continue
        seen_fields[fact.field_id] += 1
        try:
            spec = get_field_spec(fact.field_id, registry_version=registry)
            catalog_field_id = spec.field_id
        except KeyError:
            catalog_field_id = "UNRESOLVED"
        examples.append(
            FactExample(
                field_id=fact.field_id,
                catalog_field_id=catalog_field_id,
                value=fact.raw_value[:240],
                polarity=fact.polarity.value,
                subject_scope=fact.subject.scope.value,
                quote=fact.quote[:320],
            )
        )

    return RegistryDocumentReport(
        document_id=path.stem,
        registry=registry,
        language=language,
        characters=len(text),
        windows=len(run.windows),
        provider_calls=run.provider_calls,
        fact_count=len(run.facts),
        supported_count=len(supported),
        source_field_counts=source_counts,
        catalog_found_counts=catalog_found,
        evidence_status_counts=status_counts,
        rejection_counts=rejection_counts,
        rejections=[
            RejectionReport(
                window_id=rejection.window_id,
                reason=rejection.reason,
                detail=rejection.detail[:500],
            )
            for rejection in run.rejections[:100]
        ],
        unresolved_fields=unresolved,
        non_catalog_chain_fields=non_catalog_chain_fields,
        examples=examples,
    )


def _compare(
    v1: RegistryDocumentReport,
    v2: RegistryDocumentReport,
) -> DocumentComparison:
    v1_found = set(v1.catalog_found_counts)
    v2_found = set(v2.catalog_found_counts)
    return DocumentComparison(
        document_id=v1.document_id,
        v1_fact_count=v1.fact_count,
        v2_fact_count=v2.fact_count,
        v1_catalog_found=sorted(v1_found),
        v2_catalog_found=sorted(v2_found),
        v2_added_catalog_fields=sorted(v2_found - v1_found),
        v1_only_catalog_fields=sorted(v1_found - v2_found),
        v1_rejection_counts=v1.rejection_counts,
        v2_rejection_counts=v2.rejection_counts,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=Path, default=_DEFAULT_SAMPLES)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--example-limit", type=int, default=3)
    args = parser.parse_args()

    paths = sorted(
        path
        for path in args.samples.iterdir()
        if path.is_file() and path.suffix.lower() in {".pdf", ".txt", ".md"}
    )
    if not paths:
        parser.error(f"no PDF/TXT/MD samples found in {args.samples}")

    reports: list[RegistryDocumentReport] = []
    comparisons: list[DocumentComparison] = []
    for path in paths:
        text = _read_text(path)
        if not text.strip():
            continue
        v1 = _run_registry(path, text, "v1", args.example_limit)
        v2 = _run_registry(path, text, "v2", args.example_limit)
        reports.extend([v1, v2])
        comparisons.append(_compare(v1, v2))
        print(
            f"{path.stem}: v1 facts={v1.fact_count} found={sum(v1.catalog_found_counts.values())} "
            f"rejections={v1.rejection_counts}; "
            f"v2 facts={v2.fact_count} found={sum(v2.catalog_found_counts.values())} "
            f"rejections={v2.rejection_counts} unresolved={v2.unresolved_fields}"
        )

    payload: dict[str, Any] = {
        "method": "offline deterministic rules + empty fake extractor + supported fake verifier",
        "reports": [asdict(report) for report in reports],
        "comparisons": [asdict(comparison) for comparison in comparisons],
    }
    rendered = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"wrote {args.output}")
    else:
        print(rendered)

    invalid = [
        report.document_id
        for report in reports
        if report.unresolved_fields or report.non_catalog_chain_fields
    ]
    return 1 if invalid else 0


if __name__ == "__main__":
    raise SystemExit(main())
