"""Deterministic clinical/genetic context rules for registry v2.

The patterns deliberately extract only explicit source text. They do not infer
zygosity from inheritance, consequence from HGVS coordinates, a diagnosis from
a gene, or an ACMG classification from criterion codes. Every hit carries the
exact source span so the outer extractor can build a verbatim quote and run the
normal assertion/subject checks.
"""

from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class ClinicalHit:
    """One explicit clinical/genetic mention."""

    field_id: str
    raw_value: str
    span: tuple[int, int]
    rule_id: str


_ZYGOSITY_RE = re.compile(
    r"("
    r"(?<![A-Za-z])(?:"
    r"compound[^\S\r\n]+heterozygosity|compound[^\S\r\n]+heterozygous|"
    r"double[^\S\r\n]+heterozygosity|double[^\S\r\n]+heterozygous|"
    r"heterozygosity|homozygosity|hemizygosity|"
    r"heterozygous|homozygous|hemizygous"
    r")(?![A-Za-z])|"
    r"复合杂合子?|杂合子?|纯合子?|半合子?"
    r")",
    re.IGNORECASE,
)
_CONSEQUENCE_RE = re.compile(
    r"(?<![A-Za-z])("
    r"splice(?:-|[^\S\r\n])(?:site|donor|acceptor)(?:[^\S\r\n]+variant)?|"
    r"frameshift|nonsense|missense|synonymous|"
    r"stop(?:-|[^\S\r\n])gain(?:ed)?|stop(?:-|[^\S\r\n])loss|"
    r"in-frame[^\S\r\n]+(?:deletion|insertion)|start-loss|"
    r"错义(?:突变)?|无义(?:突变)?|移码(?:突变)?|同义(?:突变)?|"
    r"剪接(?:位点|供体|受体)(?:突变)?|"
    r"终止密码子(?:获得|缺失)|框内(?:缺失|插入)"
    r")(?![A-Za-z])",
    re.IGNORECASE,
)
_CLASSIFICATION_RE = re.compile(
    r"(?<![A-Za-z])("
    r"likely[^\S\r\n]+pathogenic|pathogenic|likely[^\S\r\n]+benign|benign|"
    r"variant[^\S\r\n]+of[^\S\r\n]+uncertain[^\S\r\n]+significance|"
    r"uncertain[^\S\r\n]+significance|VUS|"
    r"可能致病性|可能致病|致病性意义未明|意义未明|可能良性|良性|致病性|致病"
    r")(?![A-Za-z])",
    re.IGNORECASE,
)
_CLASSIFICATION_CONTEXT_RE = re.compile(
    r"\bACMG\b|\bAMP\b|classif|interpret|categoriz|assigned\s+(?:a\s+)?(?:pathogenic|benign)|"
    r"分类|分级|判定|评为|评定",
    re.IGNORECASE,
)
_ACMG_CODE_RE = re.compile(
    r"(?<![A-Za-z0-9])("
    r"PVS1|PS[1-4]|PM[1-6]|PP[1-5]|BA1|BS[1-4]|BP[1-7]"
    r"(?:_(?:Supporting|Moderate|Strong|VeryStrong))?"
    r")(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_DIAGNOSIS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:was|were|is|are|been|being)\s+(?:not\s+)?(?:diagnosed|confirmed)\s+"
        r"(?:with|as)\s+(?P<value>[^.;!?]{2,120})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:diagnosis|diagnoses)\s+of\s+(?P<value>[^.;!?]{2,120})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:received|given|had)\s+(?:a\s+)?(?:confirmed\s+)?diagnosis\s+of\s+"
        r"(?P<value>[^.;!?]{2,120})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bdiagnosed\s+(?:with|as)\s+(?P<value>[^.;!?]{2,120})",
        re.IGNORECASE,
    ),
    re.compile(r"\bdiagnosis\s*[:：]\s*(?P<value>[^.;!?]{2,120})", re.IGNORECASE),
    re.compile(r"(?:被)?(?:诊断|确诊)(?:为|是)\s*(?P<value>[^，。；！？]{2,120})"),
    re.compile(r"(?:诊断|确诊)\s*[:：]\s*(?P<value>[^，。；！？]{2,120})"),
)
_DIAGNOSIS_TRAILING_RE = re.compile(
    r"\s+(?:"
    r"at\s+(?:the\s+)?age|at\s+presentation|when\s|after\s|before\s|following\s|"
    r"because\s|due\s+to\s|under\s|over\s|older\s+than|younger\s+than|aged\s|"
    r"together\s+with|"
    r"(?:was|were)\s+(?:made|confirmed|established)|"
    r"and\s+(?:was|were|had|has|have|showed|presented|died)"
    r")[\s\S]*$",
    re.IGNORECASE,
)
_COMPLETE_DISEASE_WORD_RE = re.compile(
    r"(?:cancer|carcinoma|syndrome|disease|disorder|deficiency|infection|failure|"
    r"hypertension|diabetes|anemia|anaemia|leukemia|leukaemia|lymphoma|tumou?r)$",
    re.IGNORECASE,
)
_NON_DIAGNOSIS_VALUES = re.compile(
    r"^(?:no|not|none|unknown|unclear|excluded|ruled\s+out|negative|无|未明|未知|排除|否定)|"
    r"\bdate\s+of\b|\bage[-\s]at\b",
    re.IGNORECASE,
)
_DIAGNOSIS_PREFIX_EXCLUSION_RE = re.compile(
    r"(?:age[-\s]at|date\s+of|time\s+of|reported\s+date\s+of)[-\s]*$|"
    r"(?:鉴别|诊断思维|诊断标准|诊断依据|确诊依据)\s*$",
    re.IGNORECASE,
)
_DIAGNOSIS_METHOD_VALUE_RE = re.compile(
    r"^(?:依据|包括|如下|标准|思维|方法|流程|步骤|鉴别|排除|需|应|进一步|"
    r"完善|采用|通过|根据|按照|结合|行|检查|检测|测序|分析)|"
    r"诊断标准|确诊依据|诊断思维|鉴别诊断",
    re.IGNORECASE,
)
_DIAGNOSIS_INCOMPLETE_END_RE = re.compile(r"[-－—的和与及或]$")
_DIAGNOSIS_VARIANT_ONLY_RE = re.compile(r"(?:突变|变异|缺失|重复)(?:后|以后)?$")
_POSTPOSED_NEGATION_RE = re.compile(
    r"^\s*(?:"
    r"(?:was|were|is|are|has|have|had)?\s*(?:not|never)\s+"
    r"(?:detected|identified|found|observed|present|confirmed|met|satisfied|fulfilled|applied)|"
    r"(?:was|were|is|are)?\s*(?:excluded|ruled\s+out|absent|negative)"
    r")\b|^\s*(?:不满足|不符合|未达到|未被采用|未发现|未检出|排除|不成立)",
    re.IGNORECASE,
)


def extract_clinical_hits(text: str) -> list[ClinicalHit]:
    """Return all explicit v2 zygosity, consequence, ACMG and diagnosis hits."""
    hits: list[ClinicalHit] = []
    claimed: list[tuple[int, int]] = []

    def overlaps(span: tuple[int, int]) -> bool:
        return any(span[0] < end and start < span[1] for start, end in claimed)

    def add(field_id: str, raw_value: str, span: tuple[int, int], rule_id: str) -> None:
        if not raw_value or overlaps(span):
            return
        claimed.append(span)
        hits.append(ClinicalHit(field_id, raw_value, span, rule_id))

    for match in _ZYGOSITY_RE.finditer(text):
        raw = match.group(1)
        prefix = text[max(0, match.start() - 40) : match.start()].lower()
        suffix = text[match.end() : match.end() + 10]
        if "heterozygosity" in raw.lower() and (
            "loss of" in prefix or "loss-of" in prefix or "loh" in prefix or "性缺失" in suffix
        ):
            continue
        add("A.zygosity", raw, match.span(1), "zygosity")

    for match in _CONSEQUENCE_RE.finditer(text):
        raw = match.group(1)
        suffix = text[match.end() : match.end() + 20].lower()
        if raw.lower() == "nonsense" and re.match(r"[-\s]+mediated\s+decay", suffix):
            continue
        add("A.variant_consequence", raw, match.span(1), "variant_consequence")

    for match in _ACMG_CODE_RE.finditer(text):
        add("A.acmg_criteria", match.group(1), match.span(1), "acmg_criteria")

    for match in _CLASSIFICATION_RE.finditer(text):
        sentence_start = max(text.rfind(separator, 0, match.start()) for separator in ".!?\n")
        sentence_end_candidates = [
            position for separator in ".!?\n" if (position := text.find(separator, match.end())) >= 0
        ]
        sentence_end = min(sentence_end_candidates) if sentence_end_candidates else len(text)
        context = text[sentence_start + 1 : sentence_end]
        if _CLASSIFICATION_CONTEXT_RE.search(context):
            add("A.acmg_classification", match.group(1), match.span(1), "acmg_classification")

    for pattern in _DIAGNOSIS_PATTERNS:
        for match in pattern.finditer(text):
            prefix = text[max(0, match.start() - 50) : match.start()]
            if _DIAGNOSIS_PREFIX_EXCLUSION_RE.search(prefix):
                continue
            raw = match.group("value")
            leading = len(raw) - len(raw.lstrip())
            raw = raw.strip().strip(",，、 ")
            raw = _DIAGNOSIS_TRAILING_RE.sub("", raw).strip().strip(",，、 ")
            if not raw or len(raw) < 2 or _NON_DIAGNOSIS_VALUES.search(raw):
                continue
            if _DIAGNOSIS_METHOD_VALUE_RE.search(raw):
                continue
            if _DIAGNOSIS_INCOMPLETE_END_RE.search(raw.rstrip()):
                continue
            if _DIAGNOSIS_VARIANT_ONLY_RE.search(raw) and not _COMPLETE_DISEASE_WORD_RE.search(raw):
                continue
            if (
                " " not in raw
                and raw.isascii()
                and not _COMPLETE_DISEASE_WORD_RE.search(raw)
            ):
                # A line-broken phrase such as "diagnosed with breast" is not a
                # complete disease value; do not store the orphaned prefix.
                continue
            start = match.start("value") + leading
            end = start + len(raw)
            add("B.diagnosis", raw, (start, end), "diagnosis")

    hits.sort(key=lambda hit: (hit.span[0], hit.span[1], hit.field_id))
    return hits


def is_postposed_negation(sentence: str, span: tuple[int, int]) -> bool:
    """Check negation immediately after a mention (for example ``PVS1 was not met``)."""
    suffix = sentence[span[1] :]
    return bool(_POSTPOSED_NEGATION_RE.search(suffix))


__all__ = [
    "ClinicalHit",
    "extract_clinical_hits",
    "is_postposed_negation",
]
