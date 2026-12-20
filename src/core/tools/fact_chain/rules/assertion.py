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

V2_NEGATION_TRIGGERS: frozenset[str] = NEGATION_TRIGGERS | frozenset(
    {
        "did not meet",
        "does not meet",
        "not meet",
        "failed to meet",
        "not satisfied",
        "no evidence for",
        "未发现",
        "未检出",
        "未见",
        "没有",
        "否认",
        "不符合",
        "不满足",
        "未达到",
        "排除",
    }
)
V2_UNCERTAINTY_TRIGGERS: frozenset[str] = UNCERTAINTY_TRIGGERS | frozenset(
    {"可能", "疑似", "疑诊", "推测", "提示", "考虑"}
)
V2_HISTORICAL_TRIGGERS: frozenset[str] = HISTORICAL_TRIGGERS | frozenset(
    {"既往", "既往史", "家族史", "此前", "曾经", "曾"}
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


def detect_assertion(
    sentence: str,
    span: tuple[int, int],
    *,
    extended: bool = False,
    ignored_uncertainty: frozenset[str] = frozenset(),
) -> Assertion:
    """Classify one mention from the clause that precedes it.

    Args:
        sentence: Sentence-level text containing the mention.
        span: Mention offsets inside ``sentence``.
        extended: Include Chinese and additional English clinical triggers.
            Registry v1 leaves this off to preserve its historical output.
        ignored_uncertainty: Terms that are part of a field's value rather
            than hedging (for example "likely" in "likely pathogenic").

    Returns:
        Negated mentions win over uncertainty, which wins over historical
        framing: a negated suspected finding is still absent.
    """
    context = _left_context(sentence, span[0])
    if extended:
        # "可能致病(性)杂合突变" hedges the classification, not the zygosity
        # or the separately listed ACMG criterion codes.
        context = context.replace("可能致病性", "致病性").replace("可能致病", "致病")
    negation = V2_NEGATION_TRIGGERS if extended else NEGATION_TRIGGERS
    uncertainty = V2_UNCERTAINTY_TRIGGERS if extended else UNCERTAINTY_TRIGGERS
    historical = V2_HISTORICAL_TRIGGERS if extended else HISTORICAL_TRIGGERS
    if _contains_trigger(context, negation):
        return Assertion(polarity="negative", certainty="asserted")
    if extended and re.search(r"(?:^|\s)no$", context):
        # English determiner immediately before the mention. Do not add bare
        # "no" to the trigger set: in Portuguese it is often the contraction
        # "em + o" ("no gene ABCC8").
        return Assertion(polarity="negative", certainty="asserted")
    if _contains_trigger(context, uncertainty - ignored_uncertainty):
        return Assertion(polarity="uncertain", certainty="suspected")
    if _contains_trigger(context, historical):
        return Assertion(polarity="positive", certainty="historical")
    return Assertion()


__all__ = [
    "Assertion",
    "HISTORICAL_TRIGGERS",
    "LEFT_CONTEXT_TOKENS",
    "NEGATION_TRIGGERS",
    "UNCERTAINTY_TRIGGERS",
    "V2_HISTORICAL_TRIGGERS",
    "V2_NEGATION_TRIGGERS",
    "V2_UNCERTAINTY_TRIGGERS",
    "detect_assertion",
]
