"""Temporal rule: Portuguese/English time expressions normalised to ISO 8601.

Absolute dates become calendar values (``2021-03``, ``2021``, ``2021-03-14``),
elapsed times become durations (``P5M``, ``P2W``) and anchored expressions keep
``type="relative"`` so the timeline builder can attach them to an event. No
guessing: a bare number without a time word produces nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from src.core.tools.fact_chain.contracts import TimeExpression

MONTHS: dict[str, int] = {
    "janeiro": 1,
    "fevereiro": 2,
    "março": 3,
    "marco": 3,
    "abril": 4,
    "maio": 5,
    "junho": 6,
    "julho": 7,
    "agosto": 8,
    "setembro": 9,
    "outubro": 10,
    "novembro": 11,
    "dezembro": 12,
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "septiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

NUMBER_WORDS: dict[str, int] = {
    "uma": 1,
    "um": 1,
    "duas": 2,
    "dois": 2,
    "três": 3,
    "tres": 3,
    "quatro": 4,
    "cinco": 5,
    "seis": 6,
    "sete": 7,
    "oito": 8,
    "nove": 9,
    "dez": 10,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}

DURATION_UNITS: dict[str, str] = {
    "ano": "Y",
    "anos": "Y",
    "year": "Y",
    "years": "Y",
    "mês": "M",
    "mes": "M",
    "meses": "M",
    "month": "M",
    "months": "M",
    "semana": "W",
    "semanas": "W",
    "week": "W",
    "weeks": "W",
    "dia": "D",
    "dias": "D",
    "day": "D",
    "days": "D",
    "hora": "H",
    "horas": "H",
    "hour": "H",
    "hours": "H",
}

_MONTHS_ALT = "|".join(sorted((re.escape(name) for name in MONTHS), key=len, reverse=True))
_MONTH_YEAR_PATTERN = re.compile(
    rf"(?<![A-Za-zÀ-ÿ])(?P<month>{_MONTHS_ALT})(?:\s+de)?\s+(?P<year>(?:19|20)\d{{2}})(?![0-9])",
    re.IGNORECASE,
)
_ISO_DATE_PATTERN = re.compile(r"(?<!\d)(?P<year>(?:19|20)\d{2})-(?P<month>\d{2})-(?P<day>\d{2})(?!\d)")
_BR_DATE_PATTERN = re.compile(r"(?<!\d)(?P<day>\d{1,2})/(?P<month>\d{1,2})/(?P<year>(?:19|20)\d{2})(?!\d)")
_YEAR_PATTERN = re.compile(r"(?<!\d)(?P<year>(?:19|20)\d{2})(?![0-9])(?!\s*(?:anos?|years?))")
_NUMBER_WORD_ALT = "|".join(sorted((re.escape(word) for word in NUMBER_WORDS), key=len, reverse=True))
_UNIT_ALT = "|".join(sorted((re.escape(unit) for unit in DURATION_UNITS), key=len, reverse=True))
_ELAPSED_PATTERN = re.compile(
    rf"(?:(?P<number>\d{{1,3}})|(?<![A-Za-zÀ-ÿ])(?P<word>{_NUMBER_WORD_ALT})(?![A-Za-zÀ-ÿ]))\s*"
    rf"(?P<unit>{_UNIT_ALT})(?![A-Za-zÀ-ÿ])",
    re.IGNORECASE,
)
_FOLLOW_UP_MARKERS: tuple[str, ...] = (
    "depois",
    "após",
    "apos",
    "mais tarde",
    "seguimento",
    "follow-up",
    "follow up",
    "posteriormente",
    "later",
)


@dataclass(frozen=True)
class TimeMatch:
    """One time expression found in the text."""

    expression: TimeExpression
    raw: str
    span: tuple[int, int]


def _duration_expression(value: int, unit_word: str, *, anchored: bool) -> TimeExpression:
    code = DURATION_UNITS[unit_word.lower()]
    return TimeExpression(
        type="relative" if anchored else "duration",
        value=f"P{value}{code}",
    )


AGE_FRAMING_MARKERS: tuple[str, ...] = ("aos", "às", "as", "idade de", "aged", "a la edad de")


def _has_age_marker(text: str, start: int, *, window: int = 12) -> bool:
    """True when an elapsed phrase actually states an age, not a duration."""
    head = text[max(0, start - window) : start].lower()
    return any(re.search(rf"(?<![A-Za-zÀ-ÿ]){re.escape(marker)}\s*$", head) for marker in AGE_FRAMING_MARKERS)


def _has_follow_up_marker(text: str, end: int, *, window: int = 30) -> bool:
    tail = text[end : end + window].lower()
    return any(marker in tail for marker in _FOLLOW_UP_MARKERS)


def extract_time_expressions(text: str) -> list[TimeMatch]:
    """Return every recognised time expression in reading order.

    Overlapping interpretations are resolved by priority: explicit month-year or
    full dates win over a bare year, and elapsed-time phrases in a follow-up
    frame become anchored relative expressions.
    """
    matches: list[TimeMatch] = []
    claimed: list[tuple[int, int]] = []

    def add(expression: TimeExpression, raw: str, span: tuple[int, int]) -> None:
        if any(span[0] < end and start < span[1] for start, end in claimed):
            return
        claimed.append(span)
        matches.append(TimeMatch(expression=expression, raw=raw, span=span))

    for match in _ISO_DATE_PATTERN.finditer(text):
        add(
            TimeExpression(type="absolute", value=match.group(0)),
            match.group(0),
            (match.start(), match.end()),
        )

    for match in _BR_DATE_PATTERN.finditer(text):
        day, month, year = int(match.group("day")), int(match.group("month")), match.group("year")
        if 1 <= month <= 12 and 1 <= day <= 31:
            value = f"{year}-{month:02d}-{day:02d}"
            add(TimeExpression(type="absolute", value=value), match.group(0), (match.start(), match.end()))

    for match in _MONTH_YEAR_PATTERN.finditer(text):
        month = MONTHS[match.group("month").lower()]
        value = f"{match.group('year')}-{month:02d}"
        add(TimeExpression(type="absolute", value=value), match.group(0), (match.start(), match.end()))

    for match in _YEAR_PATTERN.finditer(text):
        add(
            TimeExpression(type="absolute", value=match.group("year")),
            match.group("year"),
            (match.start(), match.end()),
        )

    for match in _ELAPSED_PATTERN.finditer(text):
        if _has_age_marker(text, match.start()):
            continue
        number = match.group("number")
        value = int(number) if number else NUMBER_WORDS[match.group("word").lower()]
        anchored = _has_follow_up_marker(text, match.end())
        add(
            _duration_expression(value, match.group("unit"), anchored=anchored),
            match.group(0).strip(),
            (match.start(), match.end()),
        )

    matches.sort(key=lambda item: item.span[0])
    return matches


__all__ = [
    "DURATION_UNITS",
    "MONTHS",
    "NUMBER_WORDS",
    "TimeMatch",
    "extract_time_expressions",
]
