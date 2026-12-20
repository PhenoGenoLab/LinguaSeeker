"""Tests for canonical gene/variant labels used by evidence grouping."""

from src.core.shared.identity import canonicalize_gene, canonicalize_variant


def test_gene_labels_drop_suffix_case_and_prefix() -> None:
    assert canonicalize_gene("GLA基因") == "GLA"
    assert canonicalize_gene("GLA gene") == "GLA"
    assert canonicalize_gene("gene: gla") == "GLA"
    assert canonicalize_gene("Unknown") == ""
    assert canonicalize_gene("未提及") == ""


def test_variant_labels_normalize_whitespace_prefix_and_dna_case() -> None:
    assert canonicalize_variant("c.92C > A") == "c.92C>A"
    assert canonicalize_variant("NM_000169.3:c.92C>a") == "c.92C>a"
    assert canonicalize_variant("c.316C>T; c.502C>T") == "c.316C>T; c.502C>T"
    assert canonicalize_variant("p.Arg227Ter") == "p.Arg227Ter"
    assert canonicalize_variant("unknown") == ""
