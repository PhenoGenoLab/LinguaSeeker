"""Phase 3 service orchestration for deterministic entity standardization."""

from __future__ import annotations

from dataclasses import replace

from src.core.tools.standardization.contracts import (
    EntityMatch,
    EntityMatcher,
    MatchStatus,
    StandardizationInput,
    StandardizationResult,
)
from src.core.tools.standardization.unmapped import classify_unmapped_reason
from src.core.tools.standardization.acmg_projection import AcmgReadyProjector
from src.ports.standardization import TerminologyRepository


def _with_unmapped_reason(match: EntityMatch) -> EntityMatch:
    """Attach a triage reason to an unmapped match; leave mapped matches alone."""
    if match.status is not MatchStatus.UNMAPPED or match.unmapped_reason is not None:
        return match
    return replace(match, unmapped_reason=classify_unmapped_reason(match.candidate, match.candidate.raw_text))


class StandardizationService:
    """Match candidates and orchestrate persistence side effects."""

    def __init__(self, matcher: EntityMatcher, repository: TerminologyRepository):
        self._matcher = matcher
        self._repository = repository
        self._acmg_projector = AcmgReadyProjector()

    async def run(self, input_data: StandardizationInput) -> StandardizationResult:
        """Run deterministic matching and persist the resulting normalized state."""
        await self._repository.ensure_run_parents(
            source_document_id=input_data.source_document_id,
            processing_run_id=input_data.processing_run_id,
            owner_user_id=input_data.owner_user_id,
        )
        matches_list = []
        for candidate in input_data.candidates:
            matches_list.append(_with_unmapped_reason(await self._matcher.match(candidate)))
        matches = tuple(matches_list)

        entity_ids_list = []
        for match in matches:
            entity_ids_list.append(await self._repository.upsert_normalized_entity(match))
        entity_ids = tuple(entity_ids_list)
        await self._repository.persist_run_evidence(input_data, matches)
        await self._repository.persist_bindings(input_data, matches, entity_ids)
        await self._repository.upsert_canonical_evidence(input_data, matches, entity_ids)
        await self._repository.refresh_literature_profile(
            input_data.source_document_id,
            owner_user_id=input_data.owner_user_id,
        )
        await self._repository.refresh_search_index(input_data.source_document_id)
        await self._repository.refresh_variant_index(
            input_data.source_document_id,
            owner_user_id=input_data.owner_user_id,
        )
        acmg_ready = self._acmg_projector.project(input_data, matches)
        return StandardizationResult(
            document_id=input_data.document_id,
            match_count=len(matches),
            standardized_count=sum(match.status == MatchStatus.STANDARDIZED for match in matches),
            ambiguous_count=sum(match.status == MatchStatus.AMBIGUOUS for match in matches),
            unmapped_count=sum(match.status == MatchStatus.UNMAPPED for match in matches),
            normalized_entity_ids=entity_ids,
            matches=matches,
            acmg_ready=acmg_ready,
        )
