"""UCUM unit normalisation for extracted numeric values.

The table is static on purpose: clinical case reports use a small, stable set of
units, and a wrong unit conversion is worse than an unconverted unit. Values are
numbers plus a UCUM code; no magnitude rewriting is attempted.
"""

from __future__ import annotations

# Spelled-out duration units (Portuguese, Spanish, English) -> UCUM.
DURATION_UNITS: dict[str, str] = {
    "ano": "a",
    "anos": "a",
    "year": "a",
    "years": "a",
    "mês": "mo",
    "mes": "mo",
    "meses": "mo",
    "month": "mo",
    "months": "mo",
    "semana": "wk",
    "semanas": "wk",
    "week": "wk",
    "weeks": "wk",
    "dia": "d",
    "dias": "d",
    "day": "d",
    "days": "d",
    "hora": "h",
    "horas": "h",
    "hour": "h",
    "hours": "h",
}

# Written symbols keep their UCUM form.
SYMBOL_UNITS: dict[str, str] = {
    "%": "%",
    "mmHg": "mm[Hg]",
    "cmH2O": "cm[H2O]",
    "m/s": "m/s",
    "km/h": "km/h",
    "U/L": "[IU]/L",
    "UI/L": "[IU]/L",
    "g/dL": "g/dL",
    "mg/dL": "mg/dL",
    "mmol/L": "mmol/L",
    "µg/L": "ug/L",
    "ug/L": "ug/L",
    "ng/mL": "ng/mL",
    "pg/mL": "pg/mL",
    "m": "m",
    "kg": "kg",
    "cm": "cm",
    "bpm": "/min",
}


def to_ucum(unit: str) -> str | None:
    """Return the UCUM code for a unit word or symbol, or ``None``."""
    cleaned = unit.strip().rstrip(".")
    if cleaned in SYMBOL_UNITS:
        return SYMBOL_UNITS[cleaned]
    return DURATION_UNITS.get(cleaned.casefold())


__all__ = ["DURATION_UNITS", "SYMBOL_UNITS", "to_ucum"]
