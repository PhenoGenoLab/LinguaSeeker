"""Subject rule: decide whose clinical reality a mention describes.

Case reports mix three voices in one document: the reported patient, the cohort
or literature they are compared with, and disease background prose. The rule is
deliberately blunt — a section heading plus explicit subject words — because a
wrong subject silently corrupts every downstream claim.

``assign_subject_scope`` never invents identifiers: the current case gets
``patient-1``, everything else keeps ``subject_id=None``.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from src.core.shared.tools.fact_chain.contracts import SubjectScope

CURRENT_CASE_ID = "patient-1"

CURRENT_CASE_HEADINGS: tuple[str, ...] = (
    "relato de caso",
    "relato do caso",
    "relato de casos",
    "caso clínico",
    "caso clinico",
    "descrição do caso",
    "descricao do caso",
    "apresentação do caso",
    "apresentacao do caso",
    "case report",
    "case presentation",
    "clinical case",
    "presentación del caso",
    "presentacion del caso",
    "caso clínico",
)
V2_CURRENT_CASE_HEADINGS: tuple[str, ...] = CURRENT_CASE_HEADINGS + (
    "病例介绍",
    "病例资料",
    "临床资料",
    "临床经过",
    "诊断及确诊依据",
    "确诊依据",
    "治疗与转归",
    "治疗及转归",
)
BACKGROUND_HEADINGS: tuple[str, ...] = (
    "introdução",
    "introducao",
    "discussão",
    "discussao",
    "discussion",
    "introduction",
    "revisão",
    "revisao",
    "literature review",
    "background",
    "conclusão",
    "conclusao",
    "conclusion",
    "considerações finais",
    "consideracoes finais",
)
V2_BACKGROUND_HEADINGS: tuple[str, ...] = BACKGROUND_HEADINGS + (
    "讨论",
    "诊断思维",
    "鉴别诊断",
    "参考文献",
    "文献复习",
)
CURRENT_CASE_MARKERS: tuple[str, ...] = (
    "a paciente",
    "o paciente",
    "a doente",
    "o doente",
    "a criança",
    "a crianca",
    "o lactente",
    "a lactente",
    "o probando",
    "a probanda",
    "proband",
    "the patient",
    "ela",
    "ele",
    "neste caso",
    "neste relato",
    "no presente caso",
    "el paciente",
    "la paciente",
)
EXTERNAL_CASE_MARKERS: tuple[str, ...] = (
    "outro paciente",
    "outros pacientes",
    "um segundo paciente",
    "segundo caso",
    "caso descrito na literatura",
    "previously reported",
    "reported cases",
    "other patients",
    "family member",
    "o irmão",
    "a irmã",
    "o pai",
    "a mãe",
    "otro paciente",
)
COHORT_MARKERS: tuple[str, ...] = (
    "estudo",
    "estudos",
    "coorte",
    "cohort",
    "série de casos",
    "serie de casos",
    "casuística",
    "casuistica",
    "amostra",
    "pacientes",
    "indivíduos",
    "individuos",
    "subjects",
    "participants",
    "estudio",
)

# v2-only multilingual markers. Keeping them behind ``extended`` means v1
# subject ids and fact ids remain byte-for-byte compatible.
V2_CURRENT_CASE_MARKERS: tuple[str, ...] = (
    "该患者",
    "患儿",
    "患者",
    "先证者",
    "病人",
    "本病例",
    "本例",
)
V2_EXTERNAL_CASE_MARKERS: tuple[str, ...] = (
    "family history",
    "family member",
    "his father",
    "her father",
    "his mother",
    "her mother",
    "father",
    "mother",
    "brother",
    "sister",
    "sibling",
    "son",
    "daughter",
    "grandfather",
    "grandmother",
    "uncle",
    "aunt",
    "父亲",
    "母亲",
    "哥哥",
    "弟弟",
    "姐姐",
    "妹妹",
    "兄长",
    "家族史",
    "家属",
    "儿子",
    "女儿",
)
V2_COHORT_MARKERS: tuple[str, ...] = (
    "队列",
    "研究",
    "受试者",
    "参与者",
    "患者群",
    "病例组",
    "对照组",
)
V2_NUMERIC_COHORT_RE = re.compile(
    r"\d+\s*(?:个)?(?:患者|病例|例)|"
    r"\d+\s*(?:patients|cases)\b|"
    r"\bcohort\b|队列",
    re.IGNORECASE,
)
V2_STRONG_CURRENT_CASE_MARKERS: tuple[str, ...] = (
    "该患儿",
    "本患儿",
    "本例",
    "本病例",
    "该患者",
    "本患者",
    "我们的患儿",
    "我们的患者",
)
V2_BACKGROUND_MARKERS: tuple[str, ...] = (
    "animal model",
    "mouse",
    "mice",
    "murine",
    "zebrafish",
    "in vitro",
    "cell line",
    "cell lines",
    "动物模型",
    "小鼠",
    "斑马鱼",
    "细胞系",
)


@dataclass(frozen=True)
class SubjectScopeAssignment:
    """Scope decision for one mention, with the evidence used to make it."""

    scope: SubjectScope
    subject_id: str | None = None
    reason: str = ""


def _matches(text: str, markers: tuple[str, ...]) -> str | None:
    lowered = text.lower()
    for marker in markers:
        if re.search(rf"(?<![A-Za-zÀ-ÿ]){re.escape(marker)}(?![A-Za-zÀ-ÿ])", lowered):
            return marker
    return None


def heading_scope(section_heading: str | None, *, extended: bool = False) -> SubjectScope:
    """Scope implied by a section heading alone."""
    if not section_heading:
        return SubjectScope.UNKNOWN
    current_headings = V2_CURRENT_CASE_HEADINGS if extended else CURRENT_CASE_HEADINGS
    background_headings = V2_BACKGROUND_HEADINGS if extended else BACKGROUND_HEADINGS
    if _matches(section_heading, current_headings):
        return SubjectScope.CURRENT_CASE
    if _matches(section_heading, background_headings):
        return SubjectScope.GENERAL_BACKGROUND
    return SubjectScope.UNKNOWN


def assign_subject_scope(
    sentence: str,
    section_heading: str | None,
    known_patient_mentions: list[str] | None = None,
    *,
    extended: bool = False,
) -> SubjectScopeAssignment:
    """Assign a scope to a mention using its sentence and section.

    Args:
        sentence: The sentence that contains the mention.
        section_heading: Nearest preceding section heading, if any.
        known_patient_mentions: Subject identifiers already established for the
            document. Defaults to ``["patient-1"]`` when the current case is
            detected.
        extended: Enable v2 multilingual family/current-case markers.

    Returns:
        The assignment plus a short human-readable reason for audit.
    """
    mentions = known_patient_mentions or [CURRENT_CASE_ID]
    external_markers = EXTERNAL_CASE_MARKERS + (V2_EXTERNAL_CASE_MARKERS if extended else ())
    current_markers = CURRENT_CASE_MARKERS + (V2_CURRENT_CASE_MARKERS if extended else ())
    cohort_markers = COHORT_MARKERS + (V2_COHORT_MARKERS if extended else ())
    background_markers = V2_BACKGROUND_MARKERS if extended else ()

    external = _matches(sentence, external_markers)
    if external:
        return SubjectScopeAssignment(SubjectScope.EXTERNAL_CASE, None, f"external_marker:{external}")

    section_scope = heading_scope(section_heading, extended=extended)
    has_chinese = any("一" <= char <= "鿿" for char in sentence)
    if extended and has_chinese and section_scope is SubjectScope.GENERAL_BACKGROUND:
        strong_current = _matches(sentence, V2_STRONG_CURRENT_CASE_MARKERS)
        if not strong_current:
            return SubjectScopeAssignment(
                SubjectScope.GENERAL_BACKGROUND,
                None,
                f"heading_background:{section_heading}",
            )

    if extended and V2_NUMERIC_COHORT_RE.search(sentence):
        return SubjectScopeAssignment(SubjectScope.COHORT, None, "numeric_cohort_context")

    current = _matches(sentence, current_markers)
    if current:
        return SubjectScopeAssignment(SubjectScope.CURRENT_CASE, mentions[0], f"current_case_marker:{current}")

    background = _matches(sentence, background_markers)
    if background:
        return SubjectScopeAssignment(
            SubjectScope.GENERAL_BACKGROUND,
            None,
            f"background_marker:{background}",
        )

    cohort = _matches(sentence, cohort_markers)
    if cohort:
        return SubjectScopeAssignment(SubjectScope.COHORT, None, f"cohort_marker:{cohort}")

    scope = section_scope
    if scope is SubjectScope.CURRENT_CASE:
        return SubjectScopeAssignment(scope, mentions[0], f"heading:{section_heading}")
    if scope is SubjectScope.GENERAL_BACKGROUND:
        return SubjectScopeAssignment(scope, None, f"heading:{section_heading}")
    return SubjectScopeAssignment(SubjectScope.UNKNOWN, None, "no_subject_signal")


__all__ = [
    "BACKGROUND_HEADINGS",
    "COHORT_MARKERS",
    "CURRENT_CASE_HEADINGS",
    "CURRENT_CASE_ID",
    "CURRENT_CASE_MARKERS",
    "EXTERNAL_CASE_MARKERS",
    "V2_CURRENT_CASE_MARKERS",
    "V2_EXTERNAL_CASE_MARKERS",
    "V2_COHORT_MARKERS",
    "V2_BACKGROUND_MARKERS",
    "V2_CURRENT_CASE_HEADINGS",
    "V2_BACKGROUND_HEADINGS",
    "V2_STRONG_CURRENT_CASE_MARKERS",
    "V2_NUMERIC_COHORT_RE",
    "SubjectScopeAssignment",
    "assign_subject_scope",
    "heading_scope",
]
