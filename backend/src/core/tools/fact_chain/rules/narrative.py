"""Conservative Chinese narrative rules for imaging, treatment and follow-up.

These fields are free-text in the v2 registry. Rather than extracting a single
normalized term, the rules return a verbatim clause span so the source quote
remains auditable and no terminology is rewritten. They are v2-only and
precision-oriented: a modality/treatment/follow-up cue must be in the same
clause (or the immediately following clauses) as an explicit finding,
intervention or patient-status assertion.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from src.core.tools.fact_chain.rules.clinical import ClinicalHit

_BLOCK_BOUNDARY_RE = re.compile(r"[。！？!?；;]|\.\s+")
_CLAUSE_BOUNDARY_RE = re.compile(r"[，,]")

IMAGING_CUE_RE = re.compile(
    r"(?<![A-Za-z])(?:MRI|MR|CT|PET)(?![A-Za-z])|磁共振|电子计算机断层|超声|B\s*超|彩超|X\s*线|胸片|"
    r"脑电图|心电图|肌电图|骨龄片|正位片|断层扫描",
    re.IGNORECASE,
)
IMAGING_FINDING_RE = re.compile(
    r"示|提示|可见|所见|异常|高信号|低信号|长\s*T[12]|回声|结节|包块|占位|"
    r"积液|肿大|增大|增厚|缩小|改善|未见|显示|考虑|"
    r"revealed|showed|demonstrated|abnormality|hyperintensity",
    re.IGNORECASE,
)
LAB_CLAUSE_RE = re.compile(r"血常规|肝功能|肾功能|电解质|血脂|激素水平|凝血功能|尿常规")
PATHOLOGY_CUE_RE = re.compile(r"病理|活检|镜下|免疫组化|穿刺")
PATHOLOGY_FINDING_RE = re.compile(
    r"符合|样改变|增生|浸润|硬化|脂肪变|坏死|纤维化|炎症|炎细胞|结节|"
    r"血栓|微血管病|异常|沉积物|萎缩",
)
FOLLOWUP_CUE_RE = re.compile(
    r"随访|复查|复诊|出院|至今|半年后|数月后|"
    r"\d+\s*(?:d|天|周|个月|月|年)\s*后|"
    r"目前(?=随访|病情|患儿|本例|状态|情况|仍|无)",
    re.IGNORECASE,
)
TEMPORAL_FOLLOWUP_RE = re.compile(r"\d+\s*(?:d|天|周|个月|月|年)\s*后", re.IGNORECASE)
RESPONSE_CUE_RE = re.compile(
    r"好转|进步|改善|恢复|控制|消失|停止|止血|退热|热退|稳定|平稳|缓解|减轻|"
    r"增长.*控制|加重|恶化|死亡|无明显效果|无效|不良反应|未见新病变"
)
STATUS_CUE_RE = re.compile(r"正常|异常|无贫血|低蛋白血症|复发|转移|存活|死亡|病情平稳|未见|未出现")
FOLLOWUP_PLAN_RE = re.compile(r"嘱|建议|定期|继续|门诊|电话随访|康复训练")
PATIENT_MARKER_RE = re.compile(r"患儿|患者|本例|先证者")
RECOMMENDATION_RE = re.compile(
    r"应当|应该|应\s*定期|应\s*重视|建议|可选择|可考虑|治疗目标|"
    r"对于[^，。]{0,24}患儿|主要为|早期识别"
)
TREATMENT_CUE_RE = re.compile(r"给予|予|口服|输注|静脉滴注|皮下注射|启动|嘱|术后")
TREATMENT_OBJECT_RE = re.compile(
    r"单抗|抗生素|硫胺素|生物素|酶|抑制剂|制剂|激素|蛋白|血浆|药物|"
    r"片|胶囊|注射液|治疗|手术|移植|康复训练|化疗|放疗",
)
# A modality/pathology cue can introduce several comma-separated findings.
# Limit how many following clauses inherit that context so a whole discussion
# paragraph is not labelled as imaging/pathology.
FINDING_CONTEXT_CLAUSES = 3


@dataclass(frozen=True)
class _Span:
    start: int
    end: int
    text: str


def _blocks(text: str) -> list[_Span]:
    blocks: list[_Span] = []
    start = 0
    for match in _BLOCK_BOUNDARY_RE.finditer(text):
        end = match.start()
        _append_span(blocks, text, start, end)
        start = match.end()
    _append_span(blocks, text, start, len(text))
    return blocks


def _clauses(block: _Span, text: str) -> list[_Span]:
    clauses: list[_Span] = []
    start = block.start
    for match in _CLAUSE_BOUNDARY_RE.finditer(block.text):
        end = block.start + match.start()
        _append_span(clauses, text, start, end)
        start = block.start + match.end()
    _append_span(clauses, text, start, block.end)
    return clauses


def _append_span(spans: list[_Span], text: str, start: int, end: int) -> None:
    """Append a trimmed source span with document offsets."""
    raw = text[start:end]
    leading = len(raw) - len(raw.lstrip())
    trailing = len(raw) - len(raw.rstrip())
    start += leading
    end -= trailing
    if end <= start:
        return
    spans.append(_Span(start, end, text[start:end]))


def _trim_header_line(text: str, clause: _Span, cue_start: int) -> _Span:
    """Drop a journal/page header that precedes the cue on the same clause."""
    line_start = text.rfind("\n", clause.start, cue_start) + 1
    start = max(clause.start, line_start)
    raw = text[start : clause.end]
    leading = len(raw) - len(raw.lstrip())
    start += leading
    if start == clause.start:
        return clause
    return _Span(start, clause.end, text[start : clause.end])


def extract_narrative_hits(text: str) -> list[ClinicalHit]:
    """Return imaging, pathology, treatment and follow-up facts."""
    hits: list[ClinicalHit] = []
    seen: set[tuple[str, int, int]] = set()

    def add(field_id: str, span: _Span, rule_id: str) -> None:
        if len(span.text) < 4:
            return
        key = (field_id, span.start, span.end)
        if key in seen:
            return
        seen.add(key)
        raw_value = span.text
        if "\n" in raw_value or "\r" in raw_value:
            return
        hits.append(ClinicalHit(field_id, raw_value, (span.start, span.end), rule_id))

    for block in _blocks(text):
        clauses = _clauses(block, text)
        block_recommended = bool(RECOMMENDATION_RE.search(block.text)) and "本例" not in block.text
        imaging_context = 0
        pathology_context = 0
        followup_context = 0
        treatment_context = 0
        for clause in clauses:
            has_imaging_cue = bool(IMAGING_CUE_RE.search(clause.text))
            has_pathology_cue = bool(PATHOLOGY_CUE_RE.search(clause.text))
            has_followup_cue = bool(FOLLOWUP_CUE_RE.search(clause.text))
            has_treatment_cue = bool(TREATMENT_CUE_RE.search(clause.text))
            has_response = bool(RESPONSE_CUE_RE.search(clause.text))
            has_status = bool(STATUS_CUE_RE.search(clause.text))
            recommended = block_recommended or (
                bool(RECOMMENDATION_RE.search(clause.text)) and "本例" not in clause.text
            )

            if LAB_CLAUSE_RE.search(clause.text) and not has_imaging_cue:
                imaging_context = 0
            if has_imaging_cue:
                imaging_context = FINDING_CONTEXT_CLAUSES
            elif imaging_context > 0:
                imaging_context -= 1
            if imaging_context > 0 and IMAGING_FINDING_RE.search(clause.text):
                # Cohort tables often append percentages to an imaging label
                # ("心脏超声异常 (26.7%, 4/15)") rather than state a finding.
                if "%" not in clause.text or re.search(r"患儿|本例|先证者", clause.text):
                    add("B.imaging_findings", clause, "imaging_zh")

            if has_pathology_cue:
                pathology_context = FINDING_CONTEXT_CLAUSES
            elif pathology_context > 0:
                pathology_context -= 1
            if pathology_context > 0 and PATHOLOGY_FINDING_RE.search(clause.text):
                add("B.clinical_phenotypes", clause, "pathology_zh")

            if has_treatment_cue and TREATMENT_OBJECT_RE.search(clause.text) and not recommended:
                add("B.treatment", clause, "treatment_zh")

            if has_followup_cue:
                followup_context = FINDING_CONTEXT_CLAUSES
            elif followup_context > 0:
                followup_context -= 1
            if has_treatment_cue:
                treatment_context = FINDING_CONTEXT_CLAUSES
            elif treatment_context > 0:
                treatment_context -= 1

            if followup_context > 0 and (has_followup_cue or has_response or has_status):
                has_followup_assertion = (
                    has_response
                    or has_status
                    or TEMPORAL_FOLLOWUP_RE.search(clause.text)
                    or FOLLOWUP_PLAN_RE.search(clause.text)
                    or re.search(r"随访至|电话随访", clause.text)
                    or PATIENT_MARKER_RE.search(clause.text)
                )
                if has_followup_assertion and not recommended:
                    cue = FOLLOWUP_CUE_RE.search(clause.text)
                    span = clause
                    if cue is not None and "\n" in clause.text[: cue.start()]:
                        span = _trim_header_line(text, clause, clause.start + cue.start())
                    field_id = (
                        "B.treatment_response"
                        if has_response
                        and (
                            TREATMENT_CUE_RE.search(clause.text)
                            or TEMPORAL_FOLLOWUP_RE.search(clause.text)
                            or treatment_context > 0
                        )
                        else "B.followup"
                    )
                    add(field_id, span, "followup_zh")
            elif treatment_context > 0 and has_response and not recommended:
                # A response clause after treatment is not a generic follow-up
                # status; keep it in the narrower treatment-response field.
                add("B.treatment_response", clause, "treatment_response_zh")

    hits.sort(key=lambda hit: (hit.span[0], hit.span[1], hit.field_id))
    return hits


__all__ = ["extract_narrative_hits"]
