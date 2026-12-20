"""Resolve identifiers through bibliographic providers and verify downloaded PDFs."""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Mapping
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4
from xml.etree.ElementTree import ParseError

import httpx
from lit_acquisition import OnlineAcquisitionItem, get_config
from lit_acquisition.algorithms import classify_item
from lit_acquisition.gateway import resolve_oa_url, search_provider
from lit_acquisition.llm.gate import run_relevance_gate
from lit_acquisition.net.download import DownloadSecurityError, download_file_from_url
from lit_acquisition.normalize import normalize_items

from .contracts import (
    AcquisitionAttempt,
    AcquisitionAudit,
    AcquisitionCandidate,
    AcquisitionSource,
    DocumentAcquisitionRequest,
    DocumentAcquisitionResult,
    DocumentDownloadEntry,
    LiteratureIdentifier,
)
from .core import candidate_from_row, pdf_matches_title
from .providers import pmc_archive_pdf, pubmed_summary

_FALLBACK_PROVIDER = {"pmid": "pubmed", "pmcid": "pmc", "doi": "crossref"}
_MAX_LOOKUP_SECONDS = 10.0
_MAX_DOWNLOAD_SECONDS = 20.0
_MAX_LOCATIONS = 5


def _audit_url(url: str | None) -> str | None:
    if not url:
        return None
    try:
        parts = urlsplit(url)
        if parts.scheme in ("http", "https") and parts.hostname:
            return f"{parts.scheme}://{parts.hostname}{parts.path}"
    except ValueError:
        pass
    return None


async def _resolve(
    identifier: LiteratureIdentifier, audit: AcquisitionAudit,
) -> AsyncIterator[tuple[AcquisitionCandidate, Mapping[str, object]]]:
    """Yield only authority records that explicitly echo the requested ID."""
    for provider in ("europepmc", _FALLBACK_PROVIDER[identifier.kind]):
        attempt = AcquisitionAttempt(provider=provider, stage="lookup", requested=identifier, outcome="timeout")
        audit.attempts.append(attempt)
        try:
            async with asyncio.timeout(_MAX_LOOKUP_SECONDS):
                if provider == "pubmed":
                    rows = await pubmed_summary(identifier.value, timeout=_MAX_LOOKUP_SECONDS)
                else:
                    response = await search_provider(
                        provider, identifiers={identifier.kind: identifier.value}, limit=5, timeout=_MAX_LOOKUP_SECONDS,
                    )
                    if not response.success:
                        attempt.outcome = "provider_failed"
                        attempt.detail = _warning_codes(response.warnings)
                        continue
                    rows = response.items
        except TimeoutError:
            continue
        except (httpx.HTTPError, DownloadSecurityError, ValueError) as exc:
            attempt.outcome = "provider_failed"
            attempt.detail = type(exc).__name__
            continue
        matches = []
        for row in rows:
            candidate = candidate_from_row(provider, row)
            candidate.requested = identifier
            candidate.identity_match = getattr(candidate, identifier.kind) == identifier.value
            audit.candidates.append(candidate)
            if candidate.identity_match and candidate.title:
                matches.append((candidate, row))
        attempt.outcome = "matched" if matches else "no_exact_record"
        for match in matches:
            yield match


async def _locations(
    candidate: AcquisitionCandidate, row: Mapping[str, object], audit: AcquisitionAudit,
) -> AsyncIterator[tuple[str, str]]:
    if candidate.pmcid:
        attempt = AcquisitionAttempt(
            provider="pmc_archive", stage="lookup", requested=candidate.requested, outcome="timeout",
        )
        audit.attempts.append(attempt)
        try:
            async with asyncio.timeout(_MAX_LOOKUP_SECONDS):
                archive_url = await pmc_archive_pdf(candidate.pmcid, timeout=_MAX_LOOKUP_SECONDS)
            attempt.outcome = "location_found" if archive_url else "no_location"
            if archive_url:
                yield "pmc_archive", archive_url
        except TimeoutError:
            pass
        except (httpx.HTTPError, DownloadSecurityError, ParseError, ValueError) as exc:
            attempt.outcome = "provider_failed"
            attempt.detail = type(exc).__name__
    if candidate.doi and get_config().unpaywall.email:
        attempt = AcquisitionAttempt(
            provider="unpaywall", stage="lookup", requested=candidate.requested, outcome="timeout",
        )
        audit.attempts.append(attempt)
        try:
            async with asyncio.timeout(_MAX_LOOKUP_SECONDS):
                result = await search_provider(
                    "unpaywall", identifiers={"doi": candidate.doi}, limit=1, timeout=_MAX_LOOKUP_SECONDS,
                )
            url = resolve_oa_url(result) if result.success else None
            attempt.outcome = "location_found" if url else "no_location" if result.success else "provider_failed"
            if url:
                yield "unpaywall", url
        except TimeoutError:
            pass
    if candidate.pmcid:
        yield "europepmc", f"https://europepmc.org/articles/{candidate.pmcid}?pdf=render"
        yield "pmc", f"https://pmc.ncbi.nlm.nih.gov/articles/{candidate.pmcid}/pdf/"
    links = row.get("link")
    if isinstance(links, list):
        for link in links:
            if isinstance(link, dict) and link.get("content-type") == "application/pdf":
                url = link.get("URL")
                if isinstance(url, str):
                    yield candidate.provider, url
    if candidate.doi:
        yield "publisher", f"https://doi.org/{candidate.doi}"


def _warning_codes(warnings: list[str]) -> str | None:
    """Project SDK warning codes without URLs or connection details."""
    codes = []
    for warning in warnings:
        code = warning.split(":", 1)[0]
        if code == "download_error" and (status := re.search(r"(?:Client|Server) error '(\d{3})\b", warning)):
            code = f"download_http_{status[1]}"
        if re.fullmatch(r"[a-zA-Z0-9_]{1,50}", code):
            codes.append(code)
    return ", ".join(dict.fromkeys(codes)) or None


async def _download(
    request: DocumentAcquisitionRequest,
    candidate: AcquisitionCandidate,
    audit: AcquisitionAudit,
    provider: str,
    url: str,
) -> DocumentDownloadEntry | None:
    attempt = AcquisitionAttempt(
        provider=provider, stage="download", requested=candidate.requested, outcome="timeout",
        source_url=_audit_url(url),
    )
    audit.attempts.append(attempt)
    root = Path(request.download_path)
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".acquire-", dir=root) as staging:
        try:
            async with asyncio.timeout(_MAX_DOWNLOAD_SECONDS):
                path, resolved, warnings = await download_file_from_url(url, staging, "candidate")
        except TimeoutError:
            return None
        attempt.resolved_url = _audit_url(resolved)
        if not path:
            attempt.detail = _warning_codes(warnings)
            attempt.outcome = "temporarily_unavailable" if any(
                code.startswith(("download_http_429", "download_http_5")) for code in (attempt.detail or "").split(", ")
            ) else "unavailable"
            return None
        pdf = Path(path)
        if not await asyncio.to_thread(pdf_matches_title, pdf, candidate.title or ""):
            attempt.outcome = "identity_unverified"
            return None
        attempt.outcome = "identity_verified"

        from src.core.config import get_config as get_backend_config
        from src.core.tools.acquisition.screening import (
            ScreeningInput,
            screen_documents,
            screening_detail,
            screening_enabled,
        )

        cfg = get_backend_config()
        if request.relevance_gate and screening_enabled(cfg):
            screening_attempt = AcquisitionAttempt(
                provider="variant_case", stage="relevance", requested=candidate.requested, outcome="timeout",
                source_url=attempt.source_url,
            )
            audit.attempts.append(screening_attempt)
            batch = await screen_documents(
                cfg,
                [
                    ScreeningInput(
                        doc_id="0",
                        path=path,
                        title=candidate.title or "",
                        language=request.language or "",
                    )
                ],
            )
            decision = batch.decisions.get("0")
            if batch.error:
                screening_attempt.outcome = "screening_unavailable"
                screening_attempt.detail = batch.error[:200]
            elif "0" not in batch.accepted:
                screening_attempt.outcome = "rejected"
                screening_attempt.detail = screening_detail(decision) if decision else None
                return None
            else:
                screening_attempt.outcome = "accepted"
                screening_attempt.detail = screening_detail(decision) if decision else None

        if request.literature_types:
            # A user's explicit document-type constraint is separate from paper identity.
            gate = AcquisitionAttempt(
                provider="literature_type", stage="relevance", requested=candidate.requested, outcome="timeout",
                source_url=attempt.source_url,
            )
            audit.attempts.append(gate)
            verdict = await run_relevance_gate(
                query=candidate.title or "", downloads=[{"file_path": path, "title": candidate.title}],
                delete_files=False, literature_types=request.literature_types,
            )
            judgment = next(iter(verdict.judgments), None)
            if judgment is None or judgment.error:
                gate.outcome = "classification_unavailable"
                return None
            gate.outcome = "accepted" if judgment.relevant else "type_rejected"
            gate.detail = judgment.doc_type or None
            if not judgment.relevant:
                return None
        target = root / f"{uuid4().hex}.pdf"
        pdf.replace(target)
        return DocumentDownloadEntry(file_path=str(target), pdf_url=url, resolved_url=resolved)


async def _acquire_one(
    request: DocumentAcquisitionRequest, identifier: LiteratureIdentifier, audit: AcquisitionAudit,
    result: DocumentAcquisitionResult,
) -> None:
    visited: set[str] = set()
    retry: list[tuple[AcquisitionCandidate, str, str]] = []
    async for candidate, row in _resolve(identifier, audit):
        normalized = normalize_items(candidate.provider, [row])
        item = normalized[0] if normalized else OnlineAcquisitionItem(source=candidate.provider, title=candidate.title)
        item.doi = candidate.doi
        item.identifiers.update({k: v for k, v in (("pmid", candidate.pmid), ("pmcid", candidate.pmcid)) if v})
        if request.action == "search":
            if not request.literature_types or classify_item(item) in request.literature_types:
                result.items.append(item)
                return
            audit.attempts.append(AcquisitionAttempt(
                provider="literature_type", stage="relevance", outcome="type_unverified", requested=identifier,
            ))
            continue
        if not result.items or result.items[-1] != item:
            result.items.append(item)
        async for provider, url in _locations(candidate, row, audit):
            if url in visited:
                continue
            if len(visited) >= _MAX_LOCATIONS:
                break
            visited.add(url)
            download = await _download(request, candidate, audit, provider, url)
            if download:
                result.downloads.append(download)
                return
            last = audit.attempts[-1]
            if last.stage == "download" and last.outcome in ("timeout", "temporarily_unavailable"):
                retry.append((candidate, provider, url))
            if last.stage == "relevance":
                # Re-fetching this verified article cannot change its document type.
                return
    for candidate, provider, url in retry[:1]:
        if download := await _download(request, candidate, audit, provider, url):
            result.downloads.append(download)


async def acquire_identifiers(
    request: DocumentAcquisitionRequest, identifiers: list[LiteratureIdentifier],
) -> DocumentAcquisitionResult:
    """Bound all provider fallbacks by the existing acquisition request budget."""
    audit = AcquisitionAudit(route="identifier", identifiers=identifiers)
    result = DocumentAcquisitionResult(success=False, source=AcquisitionSource.ONLINE, audit=audit)
    try:
        async with asyncio.timeout(request.timeout):
            for identifier in identifiers[:request.limit]:
                await _acquire_one(request, identifier, audit, result)
    except TimeoutError:
        result.warnings.append("The identifier acquisition time budget was exhausted.")
    result.success = bool(result.items if request.action == "search" else result.downloads)
    if not result.success:
        if any(attempt.provider == "variant_case" and attempt.outcome == "rejected" for attempt in audit.attempts):
            result.error_code = "screening_rejected"
            result.error = "The article did not pass variant-case screening."
        elif any(attempt.stage == "relevance" for attempt in audit.attempts):
            result.error_code = "literature_type_unverified"
            result.error = "The requested literature type could not be confirmed."
        elif result.items and any(
            attempt.stage == "download" and attempt.outcome in ("timeout", "temporarily_unavailable")
            for attempt in audit.attempts
        ):
            result.error_code = "fulltext_service_unavailable"
            result.error = "The article was found, but one or more full-text sources timed out or were unavailable."
        elif result.items:
            result.error_code = "fulltext_unavailable"
            result.error = "The article was found, but no PDF matching its identity was available."
        elif result.warnings or any(a.outcome in ("timeout", "provider_failed") for a in audit.attempts):
            result.error_code = "lookup_unavailable"
            result.error = "The identifier lookup did not finish successfully."
        else:
            result.error_code = "identifier_not_found"
            result.error = "No matching article was found for the identifier."
    return result
