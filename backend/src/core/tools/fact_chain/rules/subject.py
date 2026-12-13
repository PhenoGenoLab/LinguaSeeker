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


def heading_scope(section_heading: str | None) -> SubjectScope:
    """Scope implied by a section heading alone."""
    if not section_heading:
        return SubjectScope.UNKNOWN
    if _matches(section_heading, CURRENT_CASE_HEADINGS):
        return SubjectScope.CURRENT_CASE
    if _matches(section_heading, BACKGROUND_HEADINGS):
        return SubjectScope.GENERAL_BACKGROUND
    return SubjectScope.UNKNOWN


def assign_subject_scope(
    sentence: str,
    section_heading: str | None,
    known_patient_mentions: list[str] | None = None,
) -> SubjectScopeAssignment:
    """Assign a scope to a mention using its sentence and section.

    Args:
        sentence: The sentence that contains the mention.
        section_heading: Nearest preceding section heading, if any.
        known_patient_mentions: Subject identifiers already established for the
            document. Defaults to ``["patient-1"]`` when the current case is
            detected.

    Returns:
        The assignment plus a short human-readable reason for audit.
    """
    mentions = known_patient_mentions or [CURRENT_CASE_ID]

    external = _matches(sentence, EXTERNAL_CASE_MARKERS)
    if external:
        return SubjectScopeAssignment(SubjectScope.EXTERNAL_CASE, None, f"external_marker:{external}")

    current = _matches(sentence, CURRENT_CASE_MARKERS)
    if current:
        return SubjectScopeAssignment(SubjectScope.CURRENT_CASE, mentions[0], f"current_case_marker:{current}")

    cohort = _matches(sentence, COHORT_MARKERS)
    if cohort:
        return SubjectScopeAssignment(SubjectScope.COHORT, None, f"cohort_marker:{cohort}")

    scope = heading_scope(section_heading)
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
    "SubjectScopeAssignment",
    "assign_subject_scope",
    "heading_scope",
]
