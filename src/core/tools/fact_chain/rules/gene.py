"""Gene-symbol rule: dictionary confirmation of HGNC symbols in free text.

Scanning is deliberate: an uppercase token that the index does not know is not a
gene. Precision-first is the right trade for this rule, because the resulting
fact is promoted into clinical evidence without a model vote.

The full HGNC set is loaded from ``database/seeds/hgnc_complete_set.tsv`` when it
is present. Until that download is available the module ships a bootstrap index
of symbols that dominate case reports, with ``hgnc_id=None`` rather than invented
identifiers.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Literal

GeneMatchType = Literal["approved", "alias", "previous"]

TOKEN_PATTERN = re.compile(r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]{1,7}(?:-\d{1,2})?)(?![A-Za-z0-9])")
_ORF_PATTERN = re.compile(r"(?<![A-Za-z0-9])([A-Z]\d{1,2}orf\d{1,2})(?![A-Za-z0-9])")

# Clinical/technical acronyms that look like gene symbols and never are one.
NON_GENE_ACRONYMS: frozenset[str] = frozenset(
    {
        "AD",
        "AR",
        "AT",
        "AV",
        "BMI",
        "BP",
        "BPM",
        "BSA",
        "BUN",
        "CBC",
        "CK",
        "CM",
        "CNS",
        "CO",
        "COPD",
        "CPAP",
        "CRP",
        "CSF",
        "CT",
        "CXR",
        "DLCO",
        "DNA",
        "ECG",
        "EEG",
        "EF",
        "EMG",
        "ENT",
        "ER",
        "ESR",
        "FEV",
        "FSH",
        "GCS",
        "GI",
        "GU",
        "HB",
        "HCO",
        "HCT",
        "HDL",
        "HIV",
        "HR",
        "ICU",
        "IM",
        "INR",
        "ITU",
        "IV",
        "KD",
        "LDH",
        "LDL",
        "LM",
        "LP",
        "LV",
        "LVEF",
        "MG",
        "MIM",
        "MRA",
        "MRI",
        "NICU",
        "NK",
        "NO",
        "NSAID",
        "NYHA",
        "O2",
        "OGTT",
        "PAP",
        "PCR",
        "PEEP",
        "PICU",
        "PLT",
        "PTH",
        "RA",
        "RBC",
        "RNA",
        "RR",
        "RV",
        "SAH",
        "SD",
        "SE",
        "TSH",
        "TTR",
        "URI",
        "UTI",
        "WBC",
        "WHO",
        "WT",
    }
)

# Bootstrap symbols: common monogenic disease genes in Portuguese/Spanish/English
# case reports. ``hgnc_id`` stays ``None`` because identifiers are only trusted
# when they come from the official HGNC download.
BOOTSTRAP_GENE_SYMBOLS: tuple[str, ...] = (
    "ABCC8",
    "ABCA4",
    "ACTA2",
    "ACVRL1",
    "ADA",
    "ALPL",
    "AMH",
    "APC",
    "AR",
    "ATM",
    "ATP7B",
    "BMPR2",
    "BRAF",
    "BRCA1",
    "BRCA2",
    "BTK",
    "CFTR",
    "CHD7",
    "COL1A1",
    "COL1A2",
    "COL3A1",
    "COL4A3",
    "COL4A5",
    "CREBBP",
    "CYBB",
    "CYP21A2",
    "DCLRE1C",
    "DMD",
    "DSP",
    "EFNB1",
    "EIF2AK4",
    "ENG",
    "EPCAM",
    "F8",
    "F9",
    "FBN1",
    "FBN2",
    "FGFR1",
    "FGFR2",
    "FGFR3",
    "FLCN",
    "GAA",
    "GBA",
    "GCK",
    "GLA",
    "HBB",
    "HFE",
    "HNF1A",
    "HNF1B",
    "IDUA",
    "IL2RG",
    "INS",
    "INSR",
    "JAK3",
    "KCNH2",
    "KCNJ11",
    "KCNQ1",
    "LMNA",
    "MEN1",
    "MEFV",
    "MLH1",
    "MMAB",
    "MSH2",
    "MSH6",
    "MYBPC3",
    "MYH11",
    "MYH7",
    "NF1",
    "NF2",
    "NLRP3",
    "NR5A1",
    "PALB2",
    "PAX6",
    "PHEX",
    "PKD1",
    "PKD2",
    "PMS2",
    "PROC",
    "PTEN",
    "RB1",
    "RET",
    "RYR2",
    "SCN5A",
    "SDHB",
    "SDHD",
    "SERPINC1",
    "SMAD3",
    "SMAD4",
    "SMPD1",
    "SRD5A2",
    "TGFBR1",
    "TGFBR2",
    "TMEM43",
    "TP53",
    "TSC1",
    "TSC2",
    "TTN",
    "VHL",
    "VWF",
    "WAS",
    "WT1",
)


@dataclass(frozen=True)
class GeneHit:
    """One confirmed gene mention."""

    approved_symbol: str
    hgnc_id: str | None
    match_type: GeneMatchType
    span: tuple[int, int]


@dataclass(frozen=True)
class HGNCIndex:
    """Immutable symbol -> identifier lookup with alias resolution."""

    symbols: dict[str, str | None]
    aliases: dict[str, str]
    source: str = "bootstrap"

    def __len__(self) -> int:
        return len(self.symbols)

    def lookup(self, token: str) -> tuple[str, str | None, GeneMatchType] | None:
        """Resolve one uppercase token to ``(symbol, hgnc_id, match_type)``."""
        if token in self.symbols:
            return token, self.symbols[token], "approved"
        approved = self.aliases.get(token)
        if approved is not None:
            return approved, self.symbols.get(approved), "alias"
        return None


def build_index(
    symbols: dict[str, str | None],
    *,
    aliases: dict[str, str] | None = None,
    source: str = "custom",
) -> HGNCIndex:
    """Build an index from approved symbols and alias/previous-symbol mappings."""
    clean_aliases = {
        alias.upper(): approved
        for alias, approved in (aliases or {}).items()
        if approved in symbols and alias.upper() not in symbols
    }
    return HGNCIndex(symbols=dict(symbols), aliases=clean_aliases, source=source)


def builtin_hgnc_index() -> HGNCIndex:
    """Bootstrap index shipped with the repository (no identifiers)."""
    return HGNCIndex(
        symbols={symbol: None for symbol in BOOTSTRAP_GENE_SYMBOLS},
        aliases={},
        source="bootstrap",
    )


def load_hgnc_index(tsv_path: str | Path) -> HGNCIndex:
    """Load ``hgnc_complete_set.tsv`` into a lookup index.

    Args:
        tsv_path: Path to the HGNC complete-set TSV.

    Returns:
        An index over approved symbols plus alias and previous-symbol mappings.

    Raises:
        FileNotFoundError: when the TSV is missing.
    """
    path = Path(tsv_path)
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        columns = reader.fieldnames or []
        symbol_column = _pick_column(columns, "symbol")
        id_column = _pick_column(columns, "hgnc_id")
        alias_column = _pick_column(columns, "alias_symbol", required=False)
        previous_column = _pick_column(columns, "prev_symbol", required=False)
        symbols: dict[str, str | None] = {}
        aliases: dict[str, str] = {}
        for row in reader:
            symbol = (row.get(symbol_column) or "").strip()
            if not symbol:
                continue
            symbols[symbol] = (row.get(id_column) or "").strip() or None
            for column, match_type in ((alias_column, "alias"), (previous_column, "previous")):
                if column is None:
                    continue
                for alias in (row.get(column) or "").split("|"):
                    alias = alias.strip()
                    if alias and alias not in symbols:
                        aliases[alias.upper()] = symbol
    return build_index(symbols, aliases=aliases, source=str(path))


def _pick_column(columns: list[str], name: str, *, required: bool = True) -> str | None:
    for column in columns:
        if column.strip().lower() == name:
            return column
    if required:
        raise ValueError(f"HGNC TSV is missing the {name!r} column")
    return None


def match_gene(text: str, index: HGNCIndex) -> list[GeneHit]:
    """Return confirmed gene mentions in ``text``, in reading order.

    Every hit carries the span of the token as written, so the quote can be cut
    from the frozen source without rewriting it.
    """
    hits: list[GeneHit] = []
    seen_spans: set[tuple[int, int]] = set()
    for pattern in (TOKEN_PATTERN, _ORF_PATTERN):
        for match in pattern.finditer(text):
            token = match.group(1)
            if token in NON_GENE_ACRONYMS:
                continue
            resolved = index.lookup(token)
            if resolved is None:
                continue
            symbol, hgnc_id, match_type = resolved
            span = (match.start(1), match.end(1))
            if span in seen_spans:
                continue
            seen_spans.add(span)
            hits.append(GeneHit(approved_symbol=symbol, hgnc_id=hgnc_id, match_type=match_type, span=span))
    hits.sort(key=lambda hit: hit.span[0])
    return hits


__all__ = [
    "BOOTSTRAP_GENE_SYMBOLS",
    "NON_GENE_ACRONYMS",
    "GeneHit",
    "HGNCIndex",
    "build_index",
    "builtin_hgnc_index",
    "load_hgnc_index",
    "match_gene",
]
