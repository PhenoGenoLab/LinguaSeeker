"""Local-first standardization: ontology loaders, matcher, cache and triage."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import pytest_asyncio

from src.core.tools.fact_chain.ontology import load_available_indexes
from src.core.tools.fact_chain.ontology import hpo_loader, mondo_loader, ucum_lookup
from src.core.tools.standardization.contracts import (
    BindingRole,
    EntityMatch,
    EntityType,
    MatchMethod,
    MatchStatus,
    StandardizationCandidate,
)
from src.core.tools.standardization.local_matcher import LocalOntologyMatcher
from src.core.tools.standardization.unmapped import (
    UNMAPPED_ABBREVIATION,
    UNMAPPED_LANGUAGE_GAP,
    UNMAPPED_ONTOLOGY_GAP,
    classify_unmapped_reason,
)
from src.dao.postgresql.standardization.repositories.cache import (
    CachedMapping,
    TerminologyCacheRepository,
)

SEED_HGNC = (
    "hgnc_id\tsymbol\tname\talias_symbol\tprev_symbol\n"
    "HGNC:59\tABCC8\tATP binding cassette subfamily C member 8\tSUR1\t\n"
)
SEED_OBO = """format-version: 1.2

[Term]
id: HP:0001252
name: Muscular hypotonia
synonym: "Hypotonia" EXACT []
synonym: "Low muscle tone" BROAD []
alt_id: HP:0003808

[Term]
id: HP:0002092
name: Pulmonary hypertension
synonym: "Pulmonary arterial hypertension" EXACT []
"""
# Mondo's public obographs release uses full OBO IRIs for ids.
SEED_MONDO = {
    "graphs": [
        {
            "nodes": [
                {
                    "id": "http://purl.obolibrary.org/obo/MONDO_0007254",
                    "lbl": "breast cancer",
                    "meta": {"synonyms": [{"val": "breast carcinoma", "pred": "hasExactSynonym"}]},
                },
                {
                    "id": "http://purl.obolibrary.org/obo/MONDO_9999999",
                    "lbl": "obsolete disease",
                    "meta": {"deprecated": True},
                },
            ]
        }
    ]
}


@pytest.fixture()
def seed_dir(tmp_path: Path) -> Path:
    (tmp_path / "hgnc_complete_set.tsv").write_text(SEED_HGNC, encoding="utf-8")
    (tmp_path / "hp.obo").write_text(SEED_OBO, encoding="utf-8")
    (tmp_path / "mondo.json").write_text(json.dumps(SEED_MONDO), encoding="utf-8")
    return tmp_path


def make_candidate(entity_type: EntityType, raw_text: str) -> StandardizationCandidate:
    return StandardizationCandidate(
        candidate_id="cand-1",
        entity_type=entity_type,
        role=BindingRole.MENTION,
        raw_text=raw_text,
        chain_id="chain-1",
        track="original",
    )


class _FallbackMatcher:
    def __init__(self) -> None:
        self.calls = 0

    async def match(self, candidate: StandardizationCandidate) -> EntityMatch:
        self.calls += 1
        return EntityMatch(
            candidate=candidate,
            status=MatchStatus.UNMAPPED,
            external_id=None,
            display_name=candidate.raw_text,
            rationale="fallback",
        )


def test_loaders_build_lookup_indexes_from_every_seed(seed_dir: Path) -> None:
    indexes = load_available_indexes(seed_dir, version="2026.12")

    # Variants have no local seed: they stay with the precise NM_ accession matcher.
    assert set(indexes) == {EntityType.GENE, EntityType.PHENOTYPE, EntityType.DISEASE}
    assert indexes[EntityType.GENE].lookup_exact("ABCC8")[0].ontology_id == "HGNC:59"
    assert indexes[EntityType.GENE].lookup_alias("SUR1")[0].label == "ABCC8"
    assert indexes[EntityType.PHENOTYPE].lookup_alias("pulmonary arterial hypertension")[0].ontology_id == "HP:0002092"
    assert indexes[EntityType.PHENOTYPE].lookup_alias("HP:0003808")[0].label == "Muscular hypotonia"
    assert indexes[EntityType.DISEASE].lookup_alias("breast carcinoma")[0].ontology_id == "MONDO:0007254"


def test_hpo_loader_keeps_only_exact_synonyms(tmp_path: Path) -> None:
    path = tmp_path / "hp.obo"
    path.write_text(SEED_OBO, encoding="utf-8")
    index = hpo_loader.load(path)

    assert index.lookup_alias("Hypotonia")
    assert index.lookup_alias("Low muscle tone") == []


def test_deprecated_mondo_nodes_are_skipped(tmp_path: Path) -> None:
    path = tmp_path / "mondo.json"
    path.write_text(json.dumps(SEED_MONDO), encoding="utf-8")
    index = mondo_loader.load(path)

    assert index.lookup_exact("obsolete disease") == []
    assert index.lookup_exact("breast cancer")


def test_missing_seed_files_degrade_to_an_empty_mapping(tmp_path: Path) -> None:
    assert load_available_indexes(tmp_path) == {}


def test_ucum_lookup_normalises_units() -> None:
    assert ucum_lookup.to_ucum("anos") == "a"
    assert ucum_lookup.to_ucum("mmHg") == "mm[Hg]"
    assert ucum_lookup.to_ucum("furlongs") is None


@pytest.mark.asyncio
async def test_local_matcher_resolves_genes_without_any_fallback_call(seed_dir: Path) -> None:
    indexes = load_available_indexes(seed_dir)
    fallback = _FallbackMatcher()
    matcher = LocalOntologyMatcher(indexes, fallback)

    match = await matcher.match(make_candidate(EntityType.GENE, "ABCC8"))

    assert match.status is MatchStatus.STANDARDIZED
    assert match.external_id == "HGNC:59"
    assert match.match_method is MatchMethod.PRECISE
    assert match.rationale.startswith("local_exact")
    assert fallback.calls == 0


@pytest.mark.asyncio
async def test_local_matcher_delegates_misses_unchanged(seed_dir: Path) -> None:
    indexes = load_available_indexes(seed_dir)
    fallback = _FallbackMatcher()
    matcher = LocalOntologyMatcher(indexes, fallback)

    match = await matcher.match(make_candidate(EntityType.GENE, "UNKNOWN1"))

    assert match.status is MatchStatus.UNMAPPED
    assert fallback.calls == 1


@pytest.mark.asyncio
async def test_local_matcher_without_indexes_is_a_passthrough() -> None:
    fallback = _FallbackMatcher()
    matcher = LocalOntologyMatcher({}, fallback)

    match = await matcher.match(make_candidate(EntityType.PHENOTYPE, "Hypotonia"))

    assert match.status is MatchStatus.UNMAPPED
    assert fallback.calls == 1
    assert matcher.loaded_entity_types == ()


def test_unmapped_reasons_are_classified_in_triage_order() -> None:
    gene = make_candidate(EntityType.GENE, "HAP")
    disease = make_candidate(EntityType.DISEASE, "hipertensão arterial pulmonar")
    typo = make_candidate(EntityType.PHENOTYPE, "hypotonia_")
    plain = make_candidate(EntityType.PHENOTYPE, "rare finding")

    assert classify_unmapped_reason(gene, "HAP") == UNMAPPED_ABBREVIATION
    assert classify_unmapped_reason(disease, disease.raw_text) == UNMAPPED_LANGUAGE_GAP
    assert classify_unmapped_reason(plain, "rare finding") == UNMAPPED_ONTOLOGY_GAP
    assert classify_unmapped_reason(typo, typo.raw_text) != UNMAPPED_ONTOLOGY_GAP


@pytest_asyncio.fixture
async def cache_repository(db_session):
    return TerminologyCacheRepository(db_session)


@pytest.mark.asyncio
async def test_cache_upsert_is_idempotent_and_keeps_unmapped_reasons(cache_repository, db_session) -> None:
    mapping = CachedMapping(
        source_text="HAP",
        language="pt",
        entity_type="phenotype",
        ontology_id=None,
        canonical_label=None,
        mapping_method="precise",
        mapping_status="unmapped",
        unmapped_reason=UNMAPPED_ABBREVIATION,
        ontology_version="2026.12",
    )

    await cache_repository.upsert_mappings([mapping])
    await db_session.commit()
    await cache_repository.upsert_mappings([mapping])
    await db_session.commit()

    stored = await cache_repository.get_mapping("HAP", language="pt", entity_type="phenotype")
    assert stored is not None
    assert stored.unmapped_reason == UNMAPPED_ABBREVIATION
    assert len(await cache_repository.unmapped_mappings(UNMAPPED_ABBREVIATION)) == 1


@pytest.mark.asyncio
async def test_cache_updates_a_changed_mapping(cache_repository, db_session) -> None:
    await cache_repository.upsert_mappings(
        [
            CachedMapping(
                source_text="ABCC8",
                language="pt",
                entity_type="gene",
                ontology_id=None,
                canonical_label=None,
                mapping_method="precise",
                mapping_status="unmapped",
                unmapped_reason=UNMAPPED_ONTOLOGY_GAP,
            )
        ]
    )
    await db_session.commit()

    await cache_repository.upsert_mappings(
        [
            CachedMapping(
                source_text="ABCC8",
                language="pt",
                entity_type="gene",
                ontology_id="HGNC:59",
                canonical_label="ABCC8",
                mapping_method="precise",
                mapping_status="standardized",
                ontology_version="2026.12",
            )
        ]
    )
    await db_session.commit()

    stored = await cache_repository.get_mapping("ABCC8", language="pt", entity_type="gene")
    assert stored is not None
    assert stored.ontology_id == "HGNC:59"
    assert stored.unmapped_reason is None
    assert await cache_repository.unmapped_mappings() == []
