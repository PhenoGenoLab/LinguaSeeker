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
    "依库珠单抗",
    "来曲唑",
    "螺内酯",
    "生物素",
    "硫胺素",
    "凝血酶原复合物",
    "新鲜冰冻血浆",
    "免疫球蛋白",
    "甲泼尼龙",
    "泼尼松",
    "阿司匹林",
    "华法林",
    "肝素",
    "利妥昔单抗",
    "环磷酰胺",
    "吗替麦考酚酯",
    "他克莫司",
    "环孢素",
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
        name = match.group(0).strip()
        suffix = text[match.end() : match.end() + 40]
        if name in {"生物素", "硫胺素"} and re.match(
            r"\s*[-－—]?\s*硫胺素反应性|\s*反应性",
            suffix,
        ):
            # Part of the disease name "biotin-thiamine responsive basal
            # ganglia disease", not a treatment mention.
            continue
        if name.lower() == "insulin" and re.match(
            r"\s*[-‐‑‒–—⁃]\s*like\b",
            suffix,
            re.IGNORECASE,
        ):
            # "insulin-like growth factor" is not insulin treatment.
            continue
        span = (match.start(), match.end())
        if span in seen:
            continue
        seen.add(span)
        hits.append(MedicationHit(name=match.group(0).strip(), span=span))
    hits.sort(key=lambda hit: hit.span[0])
    return hits


__all__ = ["INN_STEMS", "MEDICATION_PATTERN", "MedicationHit", "extract_medications"]
