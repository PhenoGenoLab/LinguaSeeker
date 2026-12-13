"""Value validation: the raw value must look like the field it claims.

A rule that emits ``B.age_at_presentation`` for "quarenta e oito" or a numeric
value with no digits is wrong even when the quote is verbatim. This check is
field-aware and cheap, and it runs on rule output only: model candidates already
carry a free-text value that the contract accepts.
"""

from __future__ import annotations

import re

NUMERIC_FIELDS: frozenset[str] = frozenset(
    {
        "B.age_at_presentation",
        "B.age_of_onset",
        "B.symptom_duration",
        "B.laboratory_results",
        "B.functional_test_results",
        "B.hemodynamic_findings",
    }
)

GENE_FIELD = "A.gene_symbol"
GENE_VALUE_PATTERN = re.compile(r"^[A-Z][A-Z0-9]{1,7}(?:-[A-Z0-9]{1,3})?$")
HGVS_C_PATTERN = re.compile(r"^c\.[-*?\d]")
HGVS_P_PATTERN = re.compile(r"^p\.[(A-Z*?=]")
_DIGIT = re.compile(r"\d")


def validate_value(field_id: str, raw_value: str) -> tuple[str, ...]:
    """Return every value/field mismatch for one fact."""
    value = raw_value.strip()
    if not value:
        return ("empty_value",)
    if field_id in NUMERIC_FIELDS:
        return () if _DIGIT.search(value) else ("numeric_field_without_digits",)
    if field_id == GENE_FIELD:
        return () if GENE_VALUE_PATTERN.match(value) else ("not_a_gene_symbol",)
    if field_id == "A.variant_hgvs_c":
        return () if HGVS_C_PATTERN.match(value) else ("not_an_hgvs_c",)
    if field_id == "A.variant_hgvs_p":
        return () if HGVS_P_PATTERN.match(value) else ("not_an_hgvs_p",)
    return ()


__all__ = ["GENE_FIELD", "NUMERIC_FIELDS", "validate_value"]
