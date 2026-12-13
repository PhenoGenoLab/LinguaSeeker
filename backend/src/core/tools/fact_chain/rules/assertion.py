"""Assertion rule: negation, uncertainty and historical framing (ConText-lite).

A match is only a fact if the sentence asserts it. This rule scans a bounded
left context before the mention inside the same clause, which is the part of
ConText that carries almost all of the value for Portuguese clinical prose.
MedspaCy/negation models stay an optional upgrade; this module has no external
dependency and is fully deterministic.

Triggers are Portuguese and Spanish; English is included because many source
documents mix languages in abstracts and figure captions.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

NEGATION_TRIGGERS: frozenset[str] = frozenset(
    {
        "não",
        "nao",
        "sem",
        "negativo",
        "negativa",
        "negativos",
        "negativas",
        "ausência de",
        "ausencia de",
        "ausente",
        "afastado",
        "afastada",
        "descartado",
        "descartada",
        "excluído",
        "excluido",
        "not",
        "without",
        "negative",
        "absence of",
        "no evidence of",
        "sin",
        "sin evidencia de",
        "no presenta",
    }
)
UNCERTAINTY_TRIGGERS: frozenset[str] = frozenset(
    {
        "suspeita",
        "suspeito",
        "suspeitado",
        "provável",
        "provavel",
        "presuntivo",
        "presuntiva",
        "sugere",
        "sugestivo",
        "possível",
        "possivel",
        "talvez",
        "hipótese",
        "hipotese",
        "pode",
        "poderia",
        "suspected",
        "probable",
        "likely",
        "possible",
        "sugiere",
        "probablemente",
    }
)
HISTORICAL_TRIGGERS: frozenset[str] = frozenset(
    {
        "histórico de",
        "historico de",
        "prévio",
        "previo",
        "previamente",
        "anteriormente",
        "anterior",
        "prévia",
        "previa",
        "há anos",
        "ha anos",
        "previous",
        "previously",
        "history of",
        "historia de",
    }
)

# Context window, in tokens, scanned to the left of the mention.
LEFT_CONTEXT_TOKENS = 15
_CLAUSE_BREAK = re.compile(r"[.;:!?\n]")


@dataclass(frozen=True)
class Assertion:
    """Polarity and certainty assigned to one mention."""

    polarity: str = "positive"
    certainty: str = "asserted"

    @property
    def is_asserted(self) -> bool:
        return self.polarity == "positive" and self.certainty == "asserted"


def _left_context(sentence: str, mention_start: int, tokens: int = LEFT_CONTEXT_TOKENS) -> str:
    prefix = sentence[:mention_start]
    # Only the current clause counts: "Sem febre. ABCC8 foi identificado" asserts
    # the gene even though the previous clause is negated.
    breaks = list(_CLAUSE_BREAK.finditer(prefix))
    if len(breaks) > 1:
        prefix = prefix[breaks[-2].end() :]
    words = prefix.split()
    return " ".join(words[-tokens:]).lower()


def _contains_trigger(context: str, triggers: frozenset[str]) -> bool:
    """True when a trigger appears as a whole token sequence in the context.

    Whole-token matching keeps "sem" from firing inside "semanas" and "no" from
    firing inside ordinary Portuguese prepositional phrases.
    """
    padded = f" {context} "
    for trigger in triggers:
        if re.search(rf"(?<![A-Za-zÀ-ÿ]){re.escape(trigger)}(?![A-Za-zÀ-ÿ])", padded):
            return True
    return False


def detect_assertion(sentence: str, span: tuple[int, int]) -> Assertion:
    """Classify one mention from the clause that precedes it.

    Args:
        sentence: Sentence-level text containing the mention.
        span: Mention offsets inside ``sentence``.

    Returns:
        Negated mentions win over uncertainty, which wins over historical
        framing: a negated suspected finding is still absent.
    """
    context = _left_context(sentence, span[0])
    if _contains_trigger(context, NEGATION_TRIGGERS):
        return Assertion(polarity="negative", certainty="asserted")
    if _contains_trigger(context, UNCERTAINTY_TRIGGERS):
        return Assertion(polarity="uncertain", certainty="suspected")
    if _contains_trigger(context, HISTORICAL_TRIGGERS):
        return Assertion(polarity="positive", certainty="historical")
    return Assertion()


__all__ = [
    "Assertion",
    "HISTORICAL_TRIGGERS",
    "LEFT_CONTEXT_TOKENS",
    "NEGATION_TRIGGERS",
    "UNCERTAINTY_TRIGGERS",
    "detect_assertion",
]
