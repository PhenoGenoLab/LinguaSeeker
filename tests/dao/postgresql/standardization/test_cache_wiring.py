"""The standardization runner records every mapping in the terminology cache."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from src.core.tools.standardization.contracts import (
    BindingRole,
    EntityMatch,
    EntityType,
    MatchMethod,
    MatchStatus,
    StandardizationCandidate,
)
from src.dao.postgresql.models import SourceDocument
from src.dao.postgresql.standardization.repositories.cache import TerminologyCacheRepository
from src.dao.postgresql.standardization.runner import PostgresStandardizationRunner


def make_match(*, raw_text: str, status: MatchStatus, entity_type: EntityType, ontology_id=None, reason=None):
    candidate = StandardizationCandidate(
        candidate_id=f"c-{raw_text}",
        entity_type=entity_type,
        role=BindingRole.MENTION,
        raw_text=raw_text,
        chain_id="chain-1",
        track="original",
    )
    return EntityMatch(
        candidate=candidate,
        status=status,
        external_id=ontology_id,
        display_name=raw_text,
        match_method=MatchMethod.PRECISE,
        unmapped_reason=reason,
    )


@pytest.mark.asyncio
async def test_runner_caches_mapped_and_unmapped_outcomes(db_engine_and_factory) -> None:
    session_factory = db_engine_and_factory
    document_id = uuid.uuid4()
    async with session_factory() as session:
        session.add(
            SourceDocument(
                source_document_id=document_id,
                raw_metadata={},
                source_language="pt",
            )
        )
        await session.commit()

    runner = PostgresStandardizationRunner(
        cfg=SimpleNamespace(),
        session_factory=session_factory,
        graph_rag_service=None,
    )
    matches = [
        make_match(
            raw_text="ABCC8", status=MatchStatus.STANDARDIZED, entity_type=EntityType.GENE, ontology_id="HGNC:59"
        ),
        make_match(
            raw_text="HAP",
            status=MatchStatus.UNMAPPED,
            entity_type=EntityType.PHENOTYPE,
            reason="abbreviation",
        ),
    ]

    async with session_factory() as session:
        await runner._cache_mappings(session, matches, str(document_id))
        await session.commit()

        cache = TerminologyCacheRepository(session)
        gene = await cache.get_mapping("ABCC8", language="pt", entity_type="gene")
        misses = await cache.unmapped_mappings()

    assert gene is not None
    assert gene.ontology_id == "HGNC:59"
    assert gene.mapping_status == "standardized"
    assert [miss.source_text for miss in misses] == ["HAP"]
    assert misses[0].unmapped_reason == "abbreviation"
