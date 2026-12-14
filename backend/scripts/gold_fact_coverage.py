"""Gold-quote coverage and unmatched-fact audit for the Chinese samples.

Matching is intentionally explicit:

1. NFKC-normalize text, remove whitespace and punctuation/symbols, and compare
   Chinese/English character bigrams.
2. A gold quote containing an ellipsis is split into fragments; the best
   fragment match is used.
3. ``quote_hit`` means any extracted fact's quote overlaps the gold text.
4. ``typed_hit`` additionally requires a field compatible with the gold
   ``fact_type``. ``functional_experiment`` has no corresponding v2 registry
   field and is reported as out-of-schema rather than silently remapped to
   clinical organ-function tests.

The script uses the offline rule path and the existing fake verification
provider. It does not call a real LLM or network service.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
import unicodedata
from types import SimpleNamespace
from typing import Any

import pymupdf

from src.core.shared.tools.fact_chain.contracts import SourceDocument, sha256_text
from src.core.tools.extraction.contracts import EvidenceStatus
from src.core.tools.extraction.projection import project_dual_result
from src.pipeline.skills.extraction.service import SourceFactChainService

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_GOLD_DIR = _REPO_ROOT / "gold_samples"

FACT_TYPE_FIELDS: dict[str, frozenset[str]] = {
    "allelic_phase": frozenset(
        {
            "A.gene_symbol",
            "A.variant_hgvs_c",
            "A.variant_hgvs_p",
            "A.zygosity",
            "A.variant_consequence",
        }
    ),
    "pedigree_segregation": frozenset(
        {
            "A.gene_symbol",
            "A.variant_hgvs_c",
            "A.variant_hgvs_p",
            "A.zygosity",
            "A.variant_consequence",
            "B.mode_of_inheritance_reported",
        }
    ),
    "quantitative_biochem_lab": frozenset(
        {
            "B.laboratory_results",
            "B.functional_test_results",
            "B.hemodynamic_findings",
        }
    ),
    "disease_phenotype_imaging": frozenset(
        {
            "B.clinical_phenotypes",
            "B.clinical_symptoms",
            "B.clinical_signs",
            "B.imaging_findings",
            "B.diagnosis",
        }
    ),
    "longitudinal_followup": frozenset(
        {
            "B.followup",
            "B.outcome",
            "B.treatment",
            "B.treatment_response",
            "B.symptom_duration",
        }
    ),
    # Category F variant/functional assays are deliberately not equated with
    # B.functional_test_results (clinical organ-function tests).
    "functional_experiment": frozenset(),
}

FACT_TYPE_ALIASES: dict[str, str] = {
    "phenotype": "disease_phenotype_imaging",
    "segregation": "pedigree_segregation",
    "followup": "longitudinal_followup",
    "laboratory": "quantitative_biochem_lab",
}


def canonical_fact_type(fact_type: str) -> str:
    return FACT_TYPE_ALIASES.get(fact_type, fact_type)


@dataclass(frozen=True)
class QuoteMatch:
    gold_index: int
    fact_id: str
    field_id: str
    gold_fragment: int
    gold_recall: float
    fact_precision: float
    dice: float
    exact: bool
    value_in_gold: bool

    @property
    def quote_hit(self) -> bool:
        fuzzy = min(self.gold_recall, self.fact_precision) > 0.0 and (
            self.gold_recall >= 0.62
            or (self.fact_precision >= 0.72 and self.gold_recall >= 0.12)
        )
        anchored = (
            self.value_in_gold
            and self.gold_recall >= 0.03
            and self.fact_precision >= 0.20
        )
        return self.exact or fuzzy or anchored


@dataclass
class GoldAudit:
    gold_index: int
    fact_type: str
    quote: str
    quote_hit: bool = False
    typed_hit: bool = False
    found_typed_hit: bool = False
    matched_fields: list[str] = field(default_factory=list)
    matched_fact_ids: list[str] = field(default_factory=list)
    best: QuoteMatch | None = None


@dataclass
class FactAudit:
    fact_id: str
    field_id: str
    raw_value: str
    quote: str
    polarity: str
    subject_scope: str
    evidence_status: str
    matched_gold_indexes: list[int] = field(default_factory=list)


@dataclass
class ArticleEvaluation:
    document_id: str
    registry: str
    gold_count: int
    in_schema_gold_count: int
    quote_hits: int
    typed_hits: int
    found_typed_hits: int
    by_type: dict[str, dict[str, int]]
    rejection_counts: dict[str, int]
    unresolved_fields: list[str]
    gold: list[GoldAudit]
    facts: list[FactAudit]


class EmptyExtractProvider:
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


class _Receipt:
    accepted = True
    detail = "noop"


class _Memory:
    def auto_memory(self, *, session_id: str, text: str) -> _Receipt:
        return _Receipt()


def _normalize(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    return "".join(char for char in normalized if unicodedata.category(char)[0] in {"L", "N"})


def _bigrams(text: str) -> set[str]:
    if len(text) < 2:
        return {text} if text else set()
    return {text[index : index + 2] for index in range(len(text) - 1)}


def _gold_fragments(quote: str) -> list[str]:
    fragments = [_normalize(part) for part in re.split(r"…|\.{3,}|……", quote)]
    return [fragment for fragment in fragments if len(fragment) >= 4]


def _value_forms(raw_value: str) -> set[str]:
    value = _normalize(raw_value)
    forms = {value} if value else set()
    for prefix in ("c", "p", "g"):
        if value.startswith(prefix) and len(value) > len(prefix) + 1:
            forms.add(value[len(prefix) :])
    return {form for form in forms if len(form) >= 2}


def _match(gold_index: int, fact: Any, fragment_index: int, fragment: str) -> QuoteMatch:
    fact_text = _normalize(fact.quote)
    gold_ngrams = _bigrams(fragment)
    fact_ngrams = _bigrams(fact_text)
    intersection = len(gold_ngrams & fact_ngrams)
    gold_recall = intersection / len(gold_ngrams) if gold_ngrams else 0.0
    fact_precision = intersection / len(fact_ngrams) if fact_ngrams else 0.0
    dice = (
        2 * intersection / (len(gold_ngrams) + len(fact_ngrams))
        if gold_ngrams and fact_ngrams
        else 0.0
    )
    exact = bool(fragment and fact_text) and (fragment in fact_text or fact_text in fragment)
    value_in_gold = any(form in fragment for form in _value_forms(fact.raw_value))
    return QuoteMatch(
        gold_index=gold_index,
        fact_id=fact.fact_id,
        field_id=fact.field_id,
        gold_fragment=fragment_index,
        gold_recall=round(gold_recall, 4),
        fact_precision=round(fact_precision, 4),
        dice=round(dice, 4),
        exact=exact,
        value_in_gold=value_in_gold,
    )


def _settings(registry: str) -> SimpleNamespace:
    return SimpleNamespace(
        llm=SimpleNamespace(model="offline-fast"),
        reasoning=SimpleNamespace(model="offline-reason"),
        fact_chain_field_registry=registry,
        fact_chain_rule_short_circuit=False,
    )


def evaluate_article(
    *,
    pdf_path: Path,
    annotations: list[dict[str, Any]],
    registry: str,
) -> ArticleEvaluation:
    with pymupdf.open(pdf_path) as pdf:
        text = "\n\n".join(page.get_text("text") for page in pdf)
    source = SourceDocument(
        document_id=pdf_path.stem,
        text=text,
        language="zh",
        source_hash=sha256_text(text),
    )
    service = SourceFactChainService(
        _settings(registry),
        provider=EmptyExtractProvider(),  # type: ignore[arg-type]
        memory=_Memory(),  # type: ignore[arg-type]
    )
    run = service.run(source)
    projection = project_dual_result(run)
    status_by_fact = {
        item.source.span_id.removeprefix("original-"): item.status
        for item in projection.original_result.evidence_items
        if item.source is not None
    }
    unresolved_fields = sorted(
        {
            item.field_id
            for item in projection.original_result.evidence_items
            if item.status == EvidenceStatus.UNRESOLVED
        }
    )
    rejection_counts = dict(sorted(Counter(item.reason for item in run.rejections).items()))

    gold_audits = [
        GoldAudit(
            gold_index=index,
            fact_type=canonical_fact_type(str(annotation["fact_type"])),
            quote=str(annotation["quote"]),
        )
        for index, annotation in enumerate(annotations, start=1)
    ]
    fact_audits = [
        FactAudit(
            fact_id=fact.fact_id,
            field_id=fact.field_id,
            raw_value=fact.raw_value,
            quote=fact.quote,
            polarity=fact.polarity.value,
            subject_scope=fact.subject.scope.value,
            evidence_status=status_by_fact.get(fact.fact_id, EvidenceStatus.NOT_FOUND.value),
        )
        for fact in run.facts
    ]

    for gold in gold_audits:
        fragments = _gold_fragments(gold.quote)
        for fact in run.facts:
            compatible = fact.field_id in FACT_TYPE_FIELDS.get(gold.fact_type, frozenset())
            for fragment_index, fragment in enumerate(fragments):
                match = _match(gold.gold_index, fact, fragment_index, fragment)
                if not match.quote_hit:
                    continue
                gold.quote_hit = True
                gold.matched_fact_ids.append(fact.fact_id)
                if gold.best is None or (match.exact, match.dice) > (gold.best.exact, gold.best.dice):
                    gold.best = match
                if not compatible:
                    continue
                gold.typed_hit = True
                if fact.field_id not in gold.matched_fields:
                    gold.matched_fields.append(fact.field_id)
                if status_by_fact.get(fact.fact_id) == EvidenceStatus.FOUND:
                    gold.found_typed_hit = True
                for audit in fact_audits:
                    if audit.fact_id == fact.fact_id and gold.gold_index not in audit.matched_gold_indexes:
                        audit.matched_gold_indexes.append(gold.gold_index)

    by_type: dict[str, dict[str, int]] = {}
    for fact_type in sorted(FACT_TYPE_FIELDS):
        entries = [gold for gold in gold_audits if gold.fact_type == fact_type]
        by_type[fact_type] = {
            "gold": len(entries),
            "quote_hits": sum(entry.quote_hit for entry in entries),
            "typed_hits": sum(entry.typed_hit for entry in entries),
            "found_typed_hits": sum(entry.found_typed_hit for entry in entries),
            "in_schema": int(bool(FACT_TYPE_FIELDS[fact_type])),
            "missed_gold_indexes": [entry.gold_index for entry in entries if not entry.typed_hit],
        }

    in_schema_count = sum(
        1 for gold in gold_audits if FACT_TYPE_FIELDS.get(gold.fact_type, frozenset())
    )
    return ArticleEvaluation(
        document_id=pdf_path.stem,
        registry=registry,
        gold_count=len(gold_audits),
        in_schema_gold_count=in_schema_count,
        quote_hits=sum(gold.quote_hit for gold in gold_audits),
        typed_hits=sum(gold.typed_hit for gold in gold_audits),
        found_typed_hits=sum(gold.found_typed_hit for gold in gold_audits),
        by_type=by_type,
        rejection_counts=rejection_counts,
        unresolved_fields=unresolved_fields,
        gold=gold_audits,
        facts=fact_audits,
    )


def _summary(evaluations: list[ArticleEvaluation]) -> dict[str, Any]:
    types = sorted(FACT_TYPE_FIELDS)
    by_type: dict[str, dict[str, int]] = {}
    for fact_type in types:
        rows = [evaluation.by_type[fact_type] for evaluation in evaluations]
        by_type[fact_type] = {
            key: sum(row[key] for row in rows)
            for key in ("gold", "quote_hits", "typed_hits", "found_typed_hits", "in_schema")
        }
        by_type[fact_type]["missed_gold_indexes"] = [
            f"{evaluation.document_id}#{index}"
            for evaluation in evaluations
            for index in evaluation.by_type[fact_type]["missed_gold_indexes"]
        ]
    rejection_counts = Counter(
        reason
        for evaluation in evaluations
        for reason, count in evaluation.rejection_counts.items()
        for _ in range(count)
    )
    unresolved_fields = sorted(
        {field_id for evaluation in evaluations for field_id in evaluation.unresolved_fields}
    )
    return {
        "gold": sum(evaluation.gold_count for evaluation in evaluations),
        "in_schema_gold": sum(evaluation.in_schema_gold_count for evaluation in evaluations),
        "quote_hits": sum(evaluation.quote_hits for evaluation in evaluations),
        "typed_hits": sum(evaluation.typed_hits for evaluation in evaluations),
        "found_typed_hits": sum(evaluation.found_typed_hits for evaluation in evaluations),
        "fact_count": sum(len(evaluation.facts) for evaluation in evaluations),
        "rejection_counts": dict(sorted(rejection_counts.items())),
        "unresolved_fields": unresolved_fields,
        "by_type": by_type,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold-dir", type=Path, default=_DEFAULT_GOLD_DIR)
    parser.add_argument("--gold-facts", default="gold_facts.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    gold_data = json.loads((args.gold_dir / args.gold_facts).read_text(encoding="utf-8"))
    all_evaluations: list[ArticleEvaluation] = []
    for article in gold_data["articles"]:
        annotations = article["facts"]
        for registry in ("v1", "v2"):
            evaluation = evaluate_article(
                pdf_path=args.gold_dir / article["pdf"],
                annotations=annotations,
                registry=registry,
            )
            all_evaluations.append(evaluation)
            print(
                f"{evaluation.document_id} {registry}: gold={evaluation.gold_count} "
                f"quote={evaluation.quote_hits} typed={evaluation.typed_hits} "
                f"found={evaluation.found_typed_hits} facts={len(evaluation.facts)} "
                f"rejections={evaluation.rejection_counts} unresolved={evaluation.unresolved_fields}"
            )

    summaries = {
        registry: _summary([evaluation for evaluation in all_evaluations if evaluation.registry == registry])
        for registry in ("v1", "v2")
    }
    payload = {
        "method": {
            "normalization": "NFKC; retain Unicode letters/numbers; remove whitespace and punctuation/symbols",
            "comparison": "character bigrams; exact normalized substring, gold_recall>=0.62, "
            "fact_precision>=0.72 with gold_recall>=0.12, or a normalized raw-value anchor "
            "with gold_recall>=0.03 and fact_precision>=0.20; c./p./g. prefixes are optional "
            "for the value anchor",
            "gold_ellipsis": "split into fragments; best fragment counts",
            "typed_mapping": {key: sorted(value) for key, value in FACT_TYPE_FIELDS.items()},
            "fact_type_aliases": FACT_TYPE_ALIASES,
            "functional_experiment": "out of schema: Category F assays are not clinical B.functional_test_results",
            "provider": "offline empty extractor + supported fake verifier",
        },
        "summaries": summaries,
        "articles": [asdict(evaluation) for evaluation in all_evaluations],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
