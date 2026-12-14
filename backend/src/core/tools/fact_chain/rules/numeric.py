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
CHINESE_AGE_PATTERN = re.compile(
    r"(?<![\d.])(?P<value>\d{1,2})[^\S\r\n]*(?P<unit>岁|月龄)"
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
# Original v1 expression, kept byte-for-byte for registry compatibility.
MEASUREMENT_PATTERN = re.compile(
    r"(?<!\d)(?P<value>\d{1,3}(?:[.,]\d{1,2})?)\s*(?P<unit>%|mmHg|cmH2O|m/s|km/h|U/L|UI/L|g/dL|mg/dL|mmol/L|µg/L|ug/L|ng/mL|pg/mL|kg|cm|m|bpm)(?![\w])"
)
V2_MEASUREMENT_PATTERN = re.compile(
    r"(?<!\d)(?P<value>"
    r"\d{1,3}(?:(?:\s+|,)\d{3})+(?:\.\d+)?|"
    r"\d{1,3}(?:[.,]\d{1,2})?"
    r")[^\S\r\n]*(?P<unit>"
    r"%|mmHg|cmH2O|m/s|km/h|nmol/L|mIU/mL|μmmol/L|umol/L|μmol/L|mmol/L|"
    r"U/L|UI/L|IU/L|g/dL|g/L|mg/dL|mg/L|ng/mL|pg/mL|µg/L|ug/L|"
    r"×\s*10(?:9|\^9)?/L|kg|cm|mm|m|bpm"
    r")(?![\w])"
)
PAREN_LAB_VALUE_PATTERN = re.compile(
    r"(?<![A-Za-z])(?P<marker>PT|APTT|TT)[^\S\r\n]*[（(][^）)]{0,20}[）)]"
    r"[^\S\r\n]*>?[^\S\r\n]*(?P<value>\d{1,3}(?:\.\d+)?)",
    re.IGNORECASE,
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
_LABORATORY_CONTEXT: tuple[str, ...] = (
    "serum",
    "plasma",
    "blood",
    "urine",
    "cerebrospinal",
    "csf",
    "saliva",
    "activity",
    "level",
    "levels",
    "count",
    "hemoglobin",
    "haemoglobin",
    "platelet",
    "leukocyte",
    "lymphocyte",
    "glucose",
    "creatinine",
    "cholesterol",
    "triglyceride",
    "albumin",
    "bilirubin",
    "enzyme",
    "antibody",
    "antithrombin",
    "factor",
    "igg",
    "iga",
    "igm",
    "c3",
    "c4",
    "tsh",
    "acth",
    "hormone",
    "vitamin",
    "lactate",
    "ammonia",
    "amino acid",
    "acylcarnitine",
    "lipid",
    "creatine kinase",
    "troponin",
    "natriuretic peptide",
    "hgb",
    "plt",
    "scr",
    "ldh",
    "alt",
    "ast",
    "tbil",
    "dbil",
    "alb",
    "pt",
    "aptt",
    "tt",
    "lh",
    "fsh",
    "实验室",
    "血清",
    "血浆",
    "血常规",
    "肝肾功能",
    "浓度",
    "活性",
    "蛋白",
    "酶",
    "血糖",
    "肌酐",
    "胆红素",
    "血小板",
    "白细胞",
    "红细胞",
    "凝血",
    "血红蛋白",
    "乳酸脱氢酶",
    "脱氢酶",
    "转氨酶",
    "丙氨酸",
    "门冬氨酸",
    "补体",
    "纤维蛋白原",
    "凝血酶原",
    "凝血活酶",
    "促性腺激素",
    "睾酮",
    "泌乳素",
    "黄体生成素",
    "卵泡刺激素",
)
_AGE_THRESHOLD_CONTEXT_RE = re.compile(
    r"(?:older|younger|more|less|greater|fewer)\s+than\s*$|"
    r"(?:before|after|over|above|below|under|at\s+least|past|last|previous|<|>|≤|≥)\s*$",
    re.IGNORECASE,
)
_CHINESE_FOLLOWUP_OR_ONSET_AGE_RE = re.compile(
    r"随访|复查|骨龄|发病|平均|报道|确诊|诊断|年龄在|年龄范围|目前年龄|"
    r"development|follow[-\s]up|bone\s+age",
    re.IGNORECASE,
)
_CHINESE_RANGE_AGE_RE = re.compile(
    r"[~～\-–]\s*\d+(?:\.\d+)?\s*$|"
    r"\d+(?:\.\d+)?\s*(?:岁|月龄)?\s*(?:以下|以上|之间|以内)\s*$"
)
_CHINESE_DEVELOPMENTAL_AFTER_RE = re.compile(r"抬头|翻身|独坐|行走|说话|发育")
_NON_LAB_MEASUREMENT_RE = re.compile(
    r"(?:降低|升高|下降|增长|改善|缓解|反应)幅度\s*[≥≤<>]?\s*$|"
    r"血浆疗法|plasma[^\S\r\n]+therapy|治疗有效率|response[^\S\r\n]+rate",
    re.IGNORECASE,
)
_AGE_EVENT_AFTER_RE = re.compile(
    r"^\s*,?\s*(?:she|he|they)?\s*(?:experienced|developed|had|suffered)\b",
    re.IGNORECASE,
)
_ENGLISH_AGE_SUBJECT_RE = re.compile(
    r"\b(?:patient|proband|she|he|his|her|boy|girl|man|woman|child|infant|"
    r"at\s+the\s+age\s+of|aged|admitted|presented)\b",
    re.IGNORECASE,
)
_NON_SYMPTOM_DURATION_RE = re.compile(
    r"delay|censored|sequencing|miseq|runtime|turnaround|follow[-\s]up|"
    r"after\s+(?:the\s+)?(?:initial\s+)?diagnosis|diagnostic\s+tests?|molecular\s+tests?|"
    r"software|equipment|consumable|costs?",
    re.IGNORECASE,
)
_SYMPTOM_CONTEXT: tuple[str, ...] = (
    "symptom",
    "symptoms",
    "cough",
    "fever",
    "dyspnea",
    "dyspnoea",
    "breathlessness",
    "pain",
    "seizure",
    "fatigue",
    "weakness",
    "diarrhea",
    "diarrhoea",
    "vomiting",
    "headache",
    "bleeding",
    "bruising",
    "edema",
    "oedema",
    "rash",
    "patient",
    "patients",
    "proband",
    "she",
    "he",
    "sintoma",
    "sintomas",
    "dispneia",
    "tosse",
    "febre",
    "dor",
    "convuls",
    "cansaço",
    "fadiga",
    "diarreia",
    "vômito",
    "vomito",
    "cefaleia",
    "sangramento",
    "hematoma",
    "paciente",
    "probando",
    "症状",
    "咳嗽",
    "发热",
    "疼痛",
    "乏力",
    "呼吸困难",
    "出血",
    "瘀斑",
    "癫痫",
    "腹泻",
    "呕吐",
    "头痛",
    "患儿",
    "患者",
    "先证者",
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
    value = text.strip()
    if re.fullmatch(r"\d{1,3}(?:\s+\d{3})+(?:\.\d+)?", value):
        return float(re.sub(r"\s+", "", value))
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", value):
        return float(value.replace(",", ""))
    return float(value.replace(",", "."))


def _context_before(text: str, start: int, *, window: int = 40) -> str:
    return text[max(0, start - window) : start].lower()


def _context_after(text: str, end: int, *, window: int = 60) -> str:
    return text[end : min(len(text), end + window)].lower()


def _has_duration_trigger(context: str) -> bool:
    return any(trigger in context for trigger in DURATION_TRIGGERS)


def _is_chinese_presentation_age(before: str, after: str) -> bool:
    """Accept the child's stated presenting age, not onset/follow-up/bone age."""
    if _CHINESE_FOLLOWUP_OR_ONSET_AGE_RE.search(before):
        return False
    if _CHINESE_RANGE_AGE_RE.search(before) or re.match(
        r"\s*(?:以下|以上|之间|以内|至|~|～)",
        after,
    ):
        return False
    if _CHINESE_DEVELOPMENTAL_AFTER_RE.search(after[:20]):
        return False
    if re.match(r"\s*(?:\d+\s*(?:个?月|天|d)\s*)?时", after):
        return bool(re.search(r"就诊|入院|来诊", after[:50])) and not re.search(
            r"发现|出现|外伤|发病",
            after[:50],
        )
    return bool(re.search(r"患儿|患者|先证者|男孩|女孩|男婴|女婴|男|女|就诊|入院|现年", before))


def _contains_context_term(context: str, terms: tuple[str, ...]) -> bool:
    """Match English/Portuguese words at token boundaries and Chinese by substring."""
    for raw_term in terms:
        term = raw_term.strip()
        if not term:
            continue
        if term.isascii():
            pattern = rf"(?<![A-Za-zÀ-ÿ]){re.escape(term)}(?![A-Za-zÀ-ÿ])"
            if re.search(pattern, context):
                return True
        elif term in context:
            return True
    return False


def extract_numeric_facts(text: str, *, clinical_context: bool = False) -> list[NumericFact]:
    """Return age, duration, gestational, laboratory and test facts in order.

    ``clinical_context`` enables v2 precision guards for thresholds, operational
    durations and percentages that are not laboratory results. It is opt-in so
    v1 keeps its historical output.
    """
    facts: list[NumericFact] = []
    claimed: list[tuple[int, int]] = []

    def overlaps(span: tuple[int, int]) -> bool:
        return any(span[0] < other_end and other_start < span[1] for other_start, other_end in claimed)

    def add(fact: NumericFact) -> None:
        if overlaps(fact.span):
            return
        claimed.append(fact.span)
        facts.append(fact)

    age_matches = list(AGE_PATTERN.finditer(text))
    if clinical_context:
        age_matches.extend(CHINESE_AGE_PATTERN.finditer(text))
    for match in age_matches:
        unit = _ucum(match.group("unit").split()[0])
        if unit is None:
            continue
        if clinical_context:
            before = _context_before(text, match.start(), window=60)
            after = _context_after(text, match.end(), window=30)
            if _AGE_THRESHOLD_CONTEXT_RE.search(before):
                continue
            if re.match(r"\s*(?:years?[-\s]+)?(?:later|after)\b", after) and "age of" not in before:
                continue
            if re.match(r"\s+of\b", after) and "age of" not in before:
                continue
            if re.search(r"followed\s+up|follow[-\s]up|bone\s+age|mean\s+age|median\s+age", before):
                continue
            if _AGE_EVENT_AFTER_RE.search(after) and "age of" in before:
                continue
            raw_age_unit = match.group("unit").lower()
            if raw_age_unit.startswith("year") or raw_age_unit == "yo":
                if not _ENGLISH_AGE_SUBJECT_RE.search(f"{before} {after}"):
                    continue
            if match.group("unit") in {"岁", "月龄"}:
                before_clause = re.split(r"[。；;!?\n]", before)[-1]
                if not _is_chinese_presentation_age(before_clause, after):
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
        if clinical_context:
            after = re.split(r"[.;!?\n]", _context_after(text, match.end(), window=80), maxsplit=1)[0]
            if not _contains_context_term(context, DURATION_TRIGGERS):
                continue
            if _NON_SYMPTOM_DURATION_RE.search(f"{context} {after}"):
                continue
            if not _contains_context_term(f"{context} {after}", _SYMPTOM_CONTEXT):
                continue
        elif not _has_duration_trigger(context):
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

    measurement_pattern = V2_MEASUREMENT_PATTERN if clinical_context else MEASUREMENT_PATTERN
    for match in measurement_pattern.finditer(text):
        unit_word = re.sub(r"\s+", "", match.group("unit"))
        unit = SYMBOL_UCUM.get(unit_word)
        if unit is None:
            continue
        span = (match.start(), match.end())
        if overlaps(span):
            continue
        if clinical_context:
            before = re.split(r"[.;!?\n]", _context_before(text, match.start(), window=80))[-1]
            if _NON_LAB_MEASUREMENT_RE.search(before):
                continue
            field_id = _measurement_field(before, require_laboratory_context=True)
        else:
            field_id = _measurement_field(_context_before(text, match.start()))
        if field_id is None:
            continue
        add(
            NumericFact(
                field_id=field_id,
                raw_value=match.group(0).strip(),
                unit=unit,
                normalized_value=_number(match.group("value")),
                span=span,
            )
        )

    if clinical_context:
        for match in PAREN_LAB_VALUE_PATTERN.finditer(text):
            span = (match.start(), match.end())
            if overlaps(span):
                continue
            add(
                NumericFact(
                    field_id="B.laboratory_results",
                    raw_value=match.group(0).strip(),
                    unit="s",
                    normalized_value=_number(match.group("value")),
                    span=span,
                )
            )

    facts.sort(key=lambda fact: fact.span[0])
    return facts


def _measurement_field(context: str, *, require_laboratory_context: bool = False) -> str | None:
    """Classify one measurement from its surrounding clinical context."""
    for abbreviation, field_id in MEASUREMENT_ABBREVIATIONS.items():
        if re.search(rf"\b{re.escape(abbreviation)}\b", context):
            return field_id
    if any(trigger in context for trigger in HEMODYNAMIC_CONTEXT):
        return "B.hemodynamic_findings"
    if require_laboratory_context and not _contains_context_term(context, _LABORATORY_CONTEXT):
        return None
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
