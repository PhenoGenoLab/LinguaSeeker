"""Document acquisition service — unified facade for local upload and online acquisition."""

from __future__ import annotations

import hashlib
import os
import time

from loguru import logger

from .contracts import (
    AcquisitionAttempt,
    AcquisitionAudit,
    AcquisitionSource,
    DocumentAcquisitionRequest,
    DocumentAcquisitionResult,
    DocumentDownloadEntry,
)
from .core import candidate_from_row, parse_identifier
from .local_upload.contracts import LocalStoredFile


class DocumentAcquisitionService:
    """Unified facade for document acquisition.

    Provides a single entry point for acquiring documents from different sources:
    - LOCAL: Upload files from local filesystem
    - ONLINE: Search/download literature from online providers
    """

    def __init__(self) -> None:
        self.logger = logger.bind(component="DocumentAcquisitionService")

    async def acquire(self, request: DocumentAcquisitionRequest) -> DocumentAcquisitionResult:
        """Acquire a document from the specified source.

        Args:
            request: The acquisition request.

        Returns:
            DocumentAcquisitionResult with acquisition result.
        """
        start_time = time.time()
        self.logger.debug(f"Acquisition started: source={request.source.value}")

        try:
            if request.source == AcquisitionSource.LOCAL:
                result = self._handle_upload(request)
            elif request.source == AcquisitionSource.ONLINE:
                result = await self._handle_literature(request)
            else:
                raise ValueError(f"Invalid source: {request.source}")

            result.elapsed_time = time.time() - start_time
            self.logger.debug(
                f"Acquisition completed: source={request.source.value}, "
                f"success={result.success}, elapsed_time={result.elapsed_time:.2f}s"
            )
            return result
        except ValueError as e:
            self.logger.warning(f"Acquisition failed: source={request.source.value}, error={e}")
            return DocumentAcquisitionResult(
                success=False,
                source=request.source,
                error=str(e),
                elapsed_time=time.time() - start_time,
            )
        except Exception as e:
            self.logger.error(f"Unexpected error: source={request.source.value}, error={e}")
            raise

    def _handle_upload(self, request: DocumentAcquisitionRequest) -> DocumentAcquisitionResult:
        """Handle local file upload."""
        if not request.filename:
            raise ValueError("filename is required for local upload")
        if not request.content:
            raise ValueError("content is required for local upload")

        self.logger.debug(f"Uploading file: {request.filename}")

        # File deduplication: check if a file with the same SHA256 already exists
        # in the target upload_dir (same content → same filename from store_local_file).
        if request.deduplicate and request.upload_dir:
            content_hash = hashlib.sha256(request.content).hexdigest()
            ext = os.path.splitext(request.filename)[1].lower()
            expected_path = os.path.join(request.upload_dir, f"{content_hash}{ext}")
            if os.path.exists(expected_path):
                size = os.path.getsize(expected_path)
                self.logger.debug(f"File already exists: {expected_path}")
                return DocumentAcquisitionResult(
                    success=True,
                    source=AcquisitionSource.LOCAL,
                    stored_file=LocalStoredFile(
                        file_path=expected_path,
                        sha256=content_hash,
                        original_filename=request.filename,
                        size=size,
                        content_type=request.content_type,
                    ),
                    deduplicated=True,
                    warnings=["File already exists"],
                )

        # Call local_upload module
        from .local_upload import upload_document

        result = upload_document(
            filename=request.filename,
            content=request.content,
            content_type=request.content_type,
            upload_dir=request.upload_dir,
        )

        return DocumentAcquisitionResult(
            success=result.success,
            source=AcquisitionSource.LOCAL,
            warnings=result.warnings,
            error=result.error,
            stored_file=result.stored_file,
        )

    async def _handle_literature(self, request: DocumentAcquisitionRequest) -> DocumentAcquisitionResult:
        """Resolve exact references before considering topic-search routing."""
        if not request.action:
            raise ValueError("action is required for online acquisition")
        if request.identifiers:
            parsed = [parse_identifier(value) for value in request.identifiers]
            if any(identifier is None for identifier in parsed):
                return DocumentAcquisitionResult(
                    success=False, source=AcquisitionSource.ONLINE,
                    error="Expected a valid PMID, PMCID or DOI.", error_code="invalid_identifier",
                    audit=AcquisitionAudit(route="identifier"),
                )
            identifiers = list(dict.fromkeys(identifier for identifier in parsed if identifier is not None))
        else:
            identifier = parse_identifier(request.query or "")
            identifiers = [identifier] if identifier else []
        if identifiers:
            from .identifier import acquire_identifiers

            return await acquire_identifiers(request, identifiers)
        if request.action == "search" and not request.query:
            raise ValueError("query is required for search action")

        from src.core.config import get_config
        from src.core.tools.acquisition.screening import screening_enabled

        cfg = get_config()
        screen = screening_enabled(cfg) and request.relevance_gate
        # Keep the SDK type gate only when the caller constrained document types;
        # the variant-case classifier replaces the topic-relevance gate.
        sdk_gate = request.relevance_gate and (not screen or bool(request.literature_types))

        if cfg.mcp.literature.enabled is True:
            from src.core.adapters.mcp.literature import McpLiteratureClient

            self.logger.debug("Acquiring literature through MCP server")
            mcp_result = await McpLiteratureClient(cfg).fetch(
                action=request.action,
                query=request.query,
                identifiers=request.identifiers,
                limit=request.limit,
                language=request.language,
                relevance_gate=sdk_gate,
                literature_types=request.literature_types,
                download_dir=request.download_path,
            )
            downloads = [DocumentDownloadEntry(file_path=document.path) for document in mcp_result.documents]
            warnings = list(mcp_result.warnings)
            audit = AcquisitionAudit(route="mcp")
            error_code = None
            error = None
            success = True
            if screen and downloads:
                downloads, warnings, audit, error_code, error = await self._screen_downloads(
                    cfg, downloads, request.language, warnings, audit,
                )
                success = bool(downloads)
            return DocumentAcquisitionResult(
                success=success,
                source=AcquisitionSource.ONLINE,
                warnings=warnings,
                error=error,
                error_code=error_code,
                downloads=downloads,
                audit=audit,
            )

        from lit_acquisition import (
            multilingual_acquisition_workflow,
            online_acquisition_workflow,
        )

        # ``request.timeout`` is seconds (int, 60 default) — lit-acquisition
        # expects ``timeout`` as float phase budget (5..300s, default 30s).
        # Clamp to the SDK valid range so a large outer budget is not
        # rejected by pydantic validation.
        phase_timeout = float(max(5.0, min(300.0, float(request.timeout or 60))))
        payload: dict[str, object] = {
            "action": request.action,
            "query": request.query,
            "identifiers": request.identifiers,
            "limit": request.limit,
            "download_path": request.download_path,
            "language": request.language,
            "prefer": request.prefer,
            "api_provider": request.api_provider,
            "relevance_gate": sdk_gate,
            "timeout": phase_timeout,
        }
        if request.literature_types:
            payload["literature_types"] = list(request.literature_types)

        use_multilingual = bool(request.query and request.language in (None, "", "auto"))

        if use_multilingual:
            self.logger.debug(f"Searching literature (multilingual): {request.query}")
            result = await multilingual_acquisition_workflow(payload)
        else:
            self.logger.debug(f"Searching literature (single-language): {request.query}")
            result = await online_acquisition_workflow(payload)

        # Convert raw download dicts to typed entries
        downloads = [
            DocumentDownloadEntry(
                file_path=d.get("file_path"),
                pdf_url=d.get("pdf_url"),
                resolved_url=d.get("resolved_url"),
                pre_parsed_markdown=d.get("parsed_markdown") or None,
            )
            for d in result.get("downloads", [])
        ]

        audit = AcquisitionAudit(
            route="multilingual" if use_multilingual else "search",
            candidates=[
                candidate_from_row(row.get("provider") or row.get("source") or "unknown", row)
                for row in result.get("candidate_links", [])
            ],
        )
        warnings_list = result.get("warnings", [])
        success = result.get("success", False)
        error_code = None
        # OnlineAcquisitionResponse carries failure reasons in ``warnings``
        # and has no ``error`` field, so ``result.get("error")`` is always
        # None. Surface the warnings as a concrete error so upstream layers
        # (Phase 1 adapter) don't report "Acquisition failed: None".
        error = result.get("error")

        if screen and downloads:
            downloads, warnings_list, audit, error_code, error = await self._screen_downloads(
                cfg, downloads, request.language, warnings_list, audit,
            )
            success = bool(downloads)

        if not success and not error:
            error = "; ".join(warnings_list) if warnings_list else "No candidates or downloads returned by any provider"

        return DocumentAcquisitionResult(
            success=success,
            source=AcquisitionSource.ONLINE,
            warnings=warnings_list,
            error=error,
            error_code=error_code,
            items=result.get("items", []),
            downloads=downloads,
            audit=audit,
            route=result.get("route"),
        )

    async def _screen_downloads(
        self,
        cfg,
        downloads: list[DocumentDownloadEntry],
        language: str | None,
        warnings: list[str],
        audit: AcquisitionAudit,
    ) -> tuple[list[DocumentDownloadEntry], list[str], AcquisitionAudit, str | None, str | None]:
        """Keep only downloads accepted by every configured classifier head."""
        from pathlib import Path

        from src.core.tools.acquisition.screening import (
            ScreeningInput,
            screen_documents,
            screening_detail,
        )

        if not downloads:
            return downloads, warnings, audit, None, None

        indexed: list[tuple[str, DocumentDownloadEntry]] = []
        inputs: list[ScreeningInput] = []
        for index, entry in enumerate(downloads):
            if not entry.file_path:
                continue
            doc_id = str(index)
            indexed.append((doc_id, entry))
            inputs.append(
                ScreeningInput(
                    doc_id=doc_id,
                    path=entry.file_path,
                    title=Path(entry.file_path).stem,
                    language=language or "",
                )
            )

        batch = await screen_documents(cfg, inputs)
        warnings.extend(batch.warnings)
        if batch.error:
            warnings.append(f"screening_unavailable: {batch.error}")
            return downloads, warnings, audit, None, None

        kept: list[DocumentDownloadEntry] = []
        decisions = batch.decisions
        for doc_id, entry in indexed:
            decision = decisions.get(doc_id)
            accepted = doc_id in batch.accepted
            audit.attempts.append(
                AcquisitionAttempt(
                    provider="variant_case",
                    stage="relevance",
                    outcome="accepted" if accepted else "rejected",
                    detail=screening_detail(decision) if decision else None,
                )
            )
            if accepted:
                kept.append(entry)
        if not kept:
            return kept, warnings, audit, "screening_rejected", "No document passed variant-case screening."
        return kept, warnings, audit, None, None
