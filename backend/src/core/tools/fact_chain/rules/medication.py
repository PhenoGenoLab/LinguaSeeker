"""Medication rule: INN (international nonproprietary name) dictionary matching.

Portuguese and Spanish case reports name drugs by INN, not brand, so a curated
INN lexicon is enough for a deterministic pass. Brand names and RxNorm-style
code matching are deliberately out of scope: a wrong drug fact is worse than a
missing one, and the LLM fallback still sees the window when rules are unsure.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

# INN stems that identify a drug class on their own. They are matched as suffixes
# so inflected Portuguese forms ("sildenafila") still hit.
INN_STEMS: tuple[str, ...] = (
    "ambrisentan",
    "ambrisentano",
    "apixaban",
    "azathioprina",
    "azatioprina",
    "azathioprine",
    "bosentan",
    "bosentano",
    "budesonida",
    "captopril",
    "clopidogrel",
    "colchicina",
    "corticosteroide",
    "corticoide",
    "ciclosporina",
    "cyclosporine",
    "dapagliflozina",
    "digoxina",
    "dipirona",
    "enalapril",
    "epoprostenol",
    "espironolactona",
    "furosemida",
    "furosemide",
    "glibenclamida",
    "hidroclorotiazida",
    "hydrochlorothiazide",
    "iloprost",
    "insulina",
    "insulin",
    "ivabradina",
    "losartan",
    "macitentan",
    "macitentano",
    "metformina",
    "metformin",
    "metildopa",
    "metotrexato",
    "methotrexate",
    "micofenolato",
    "mycophenolate",
    "nifedipino",
    "nitrato",
    "omeprazol",
    "prednisolona",
    "prednisona",
    "prednisone",
    "riociguat",
    "rivaroxaban",
    "sildenafila",
    "sildenafil",
    "sunitinibe",
    "tacrolimo",
    "tacrolimus",
    "tadalafila",
    "tadalafil",
    "treprostinil",
    "varfarina",
    "warfarina",
    "warfarin",
)

MEDICATION_PATTERN = re.compile(
    r"(?<![A-Za-zÀ-ÿ])(" + "|".join(sorted((re.escape(stem) for stem in INN_STEMS), key=len, reverse=True)) + r")"
    r"(?:s|es)?(?![A-Za-zÀ-ÿ])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class MedicationHit:
    """One drug mention."""

    name: str
    span: tuple[int, int]


def extract_medications(text: str) -> list[MedicationHit]:
    """Return drug mentions in ``text``, in reading order."""
    hits: list[MedicationHit] = []
    seen: set[tuple[int, int]] = set()
    for match in MEDICATION_PATTERN.finditer(text):
        span = (match.start(), match.end())
        if span in seen:
            continue
        seen.add(span)
        hits.append(MedicationHit(name=match.group(0).strip(), span=span))
    hits.sort(key=lambda hit: hit.span[0])
    return hits


__all__ = ["INN_STEMS", "MEDICATION_PATTERN", "MedicationHit", "extract_medications"]
