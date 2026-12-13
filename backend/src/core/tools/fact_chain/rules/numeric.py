"""Numeric rule: ages, gestational weeks, durations and laboratory values.

Every value is normalised to a UCUM code so downstream consumers never parse
Portuguese or English unit words. The rule refuses to guess: a number without a
recognised unit word or abbreviation yields no fact.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from src.core.tools.fact_chain.ontology.ucum_lookup import DURATION_UNITS, SYMBOL_UNITS

# Local aliases keep the rule readable; the tables live in ``ontology.ucum_lookup``.
UNIT_UCUM = DURATION_UNITS
SYMBOL_UCUM = SYMBOL_UNITS

AGE_PATTERN = re.compile(
    r"(?<!\d)(?P<value>\d{1,3})\s*(?P<unit>anos?|year?s?(?:\s+old)?|yo)(?![\w])",
    re.IGNORECASE,
)
GESTATIONAL_PATTERN = re.compile(
    r"(?<!\d)(?P<value>\d{1,2})\s*(?:semanas?|weeks?)\s+de\s+gesta[çc][ãa]o",
    re.IGNORECASE,
)
DURATION_PATTERN = re.compile(
    r"(?<!\d)(?P<value>\d{1,3})\s*(?P<unit>meses|m[êe]s|semanas?|dias?|anos?|months?|weeks?|days?|years?)(?![\w])",
    re.IGNORECASE,
)
DURATION_TRIGGERS: tuple[str, ...] = (
    "há",
    "ha ",
    "desde",
    "durante",
    "por",
    "após",
    "depois de",
    "evoluiu",
    "iniciou",
    "com",
    "for",
    "since",
    "during",
)
MEASUREMENT_PATTERN = re.compile(
    r"(?<!\d)(?P<value>\d{1,3}(?:[.,]\d{1,2})?)\s*(?P<unit>%|mmHg|cmH2O|m/s|km/h|U/L|UI/L|g/dL|mg/dL|mmol/L|µg/L|ug/L|ng/mL|pg/mL|kg|cm|m|bpm)(?![\w])"
)
MEASUREMENT_ABBREVIATIONS: dict[str, str] = {
    "dlco": "B.functional_test_results",
    "6mwd": "B.functional_test_results",
    "tc6m": "B.functional_test_results",
    "spo2": "B.functional_test_results",
    "sato2": "B.functional_test_results",
    "fev1": "B.functional_test_results",
    "cvf": "B.functional_test_results",
    "pasp": "B.hemodynamic_findings",
    "psap": "B.hemodynamic_findings",
    "papm": "B.hemodynamic_findings",
    "pvm": "B.hemodynamic_findings",
}
HEMODYNAMIC_CONTEXT: tuple[str, ...] = (
    "pressão",
    "pressao",
    "arterial pulmonar",
    "pap",
    "psap",
    "pasp",
    "hemodinâmica",
    "hemodinamica",
    "cateterismo",
)


@dataclass(frozen=True)
class NumericFact:
    """One numeric mention with its unit and normalised value."""

    field_id: str
    raw_value: str
    unit: str
    normalized_value: float
    span: tuple[int, int]


def _ucum(unit_word: str) -> str | None:
    return UNIT_UCUM.get(unit_word.lower().rstrip("."))


def _number(text: str) -> float:
    return float(text.replace(",", "."))


def _context_before(text: str, start: int, *, window: int = 40) -> str:
    return text[max(0, start - window) : start].lower()


def _has_duration_trigger(context: str) -> bool:
    return any(trigger in context for trigger in DURATION_TRIGGERS)


def extract_numeric_facts(text: str) -> list[NumericFact]:
    """Return age, duration, gestational, laboratory and test facts in order."""
    facts: list[NumericFact] = []
    claimed: list[tuple[int, int]] = []

    def overlaps(span: tuple[int, int]) -> bool:
        return any(span[0] < other_end and other_start < span[1] for other_start, other_end in claimed)

    def add(fact: NumericFact) -> None:
        if overlaps(fact.span):
            return
        claimed.append(fact.span)
        facts.append(fact)

    for match in AGE_PATTERN.finditer(text):
        unit = _ucum(match.group("unit").split()[0])
        if unit is None:
            continue
        add(
            NumericFact(
                field_id="B.age_at_presentation",
                raw_value=match.group(0).strip(),
                unit=unit,
                normalized_value=_number(match.group("value")),
                span=(match.start(), match.end()),
            )
        )

    for match in GESTATIONAL_PATTERN.finditer(text):
        add(
            NumericFact(
                field_id="B.age_at_presentation",
                raw_value=match.group(0).strip(),
                unit="wk",
                normalized_value=_number(match.group("value")),
                span=(match.start(), match.end()),
            )
        )

    for match in DURATION_PATTERN.finditer(text):
        unit = _ucum(match.group("unit"))
        if unit is None:
            continue
        span = (match.start(), match.end())
        if overlaps(span):
            continue
        context = _context_before(text, match.start())
        # A bare duration only becomes a symptom-duration fact when the sentence
        # frames it as elapsed time; otherwise it is prose ("durante 3 dias").
        if not _has_duration_trigger(context):
            continue
        add(
            NumericFact(
                field_id="B.symptom_duration",
                raw_value=match.group(0).strip(),
                unit=unit,
                normalized_value=_number(match.group("value")),
                span=span,
            )
        )

    for match in MEASUREMENT_PATTERN.finditer(text):
        unit = SYMBOL_UCUM.get(match.group("unit"))
        if unit is None:
            continue
        span = (match.start(), match.end())
        if overlaps(span):
            continue
        field_id = _measurement_field(_context_before(text, match.start()))
        add(
            NumericFact(
                field_id=field_id,
                raw_value=match.group(0).strip(),
                unit=unit,
                normalized_value=_number(match.group("value")),
                span=span,
            )
        )

    facts.sort(key=lambda fact: fact.span[0])
    return facts


def _measurement_field(context: str) -> str:
    """Classify one measurement from the words written before it."""
    for abbreviation, field_id in MEASUREMENT_ABBREVIATIONS.items():
        if re.search(rf"\b{re.escape(abbreviation)}\b", context):
            return field_id
    if any(trigger in context for trigger in HEMODYNAMIC_CONTEXT):
        return "B.hemodynamic_findings"
    return "B.laboratory_results"


__all__ = [
    "AGE_PATTERN",
    "DURATION_PATTERN",
    "DURATION_TRIGGERS",
    "GESTATIONAL_PATTERN",
    "HEMODYNAMIC_CONTEXT",
    "MEASUREMENT_ABBREVIATIONS",
    "MEASUREMENT_PATTERN",
    "NumericFact",
    "SYMBOL_UCUM",
    "UNIT_UCUM",
    "extract_numeric_facts",
]
