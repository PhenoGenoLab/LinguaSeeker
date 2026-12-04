"""Data types for document acquisition module."""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from lit_acquisition import OnlineAcquisitionItem, OnlineAcquisitionRouteInfo

from .local_upload.contracts import LocalStoredFile


class AcquisitionSource(str, Enum):
    """Document acquisition source type."""

    LOCAL = "local"
    ONLINE = "online"


@dataclass(frozen=True)
class DocumentDownloadEntry:
    """A single download result from online acquisition.

    ``pre_parsed_markdown`` is set when the acquisition pipeline already
    submitted the PDF to MinerU (multilingual workflow's early parse).
    Downstream Phase 1 can use it to skip MinerU re-parsing.
    """

    file_path: Optional[str] = None
    pdf_url: Optional[str] = None
    resolved_url: Optional[str] = None
    pre_parsed_markdown: Optional[str] = None


@dataclass
class DocumentAcquisitionRequest:
    """Unified request for document acquisition."""

    source: AcquisitionSource
    # local upload parameters
    filename: Optional[str] = None
    content: Optional[bytes] = None
    content_type: Optional[str] = None
    upload_dir: Optional[str] = None
    deduplicate: bool = False
    # online acquisition parameters
    action: Optional[str] = None
    query: Optional[str] = None
    identifiers: Optional[List[str]] = None
    limit: int = 20
    download_path: str = "./downloads"
    language: Optional[str] = "auto"
    prefer: str = "auto"
    api_provider: Optional[str] = None
    use_cache: bool = True
    max_retries: int = 3
    timeout: int = 60
    proxy: Optional[str] = None
    # LLM relevance gate controls (forwarded to online_acquisition workflow)
    relevance_gate: bool = True
    literature_types: Optional[List[str]] = None


IdentifierKind = Literal["pmid", "pmcid", "doi"]


class LiteratureIdentifier(BaseModel, frozen=True):
    kind: IdentifierKind
    value: str


class AcquisitionCandidate(BaseModel):
    provider: str
    requested: LiteratureIdentifier | None = None
    title: str | None = None
    doi: str | None = None
    pmid: str | None = None
    pmcid: str | None = None
    identity_match: bool | None = None


class AcquisitionAttempt(BaseModel):
    provider: str
    stage: Literal["lookup", "download", "relevance"]
    outcome: str
    requested: LiteratureIdentifier | None = None
    source_url: str | None = None
    resolved_url: str | None = None
    detail: str | None = None


class AcquisitionAudit(BaseModel):
    """Candidate and attempt lineage scoped to one pipeline run."""

    route: Literal["identifier", "multilingual", "search", "mcp"]
    identifiers: list[LiteratureIdentifier] = Field(default_factory=list)
    candidates: list[AcquisitionCandidate] = Field(default_factory=list)
    attempts: list[AcquisitionAttempt] = Field(default_factory=list)


@dataclass
class DocumentAcquisitionResult:
    """Unified result for document acquisition."""

    success: bool
    source: AcquisitionSource
    warnings: List[str] = field(default_factory=list)
    error: Optional[str] = None
    # local upload result fields
    stored_file: Optional[LocalStoredFile] = None
    deduplicated: bool = False
    # online acquisition result fields
    items: List[OnlineAcquisitionItem] = field(default_factory=list)
    downloads: List[DocumentDownloadEntry] = field(default_factory=list)
    route: Optional[OnlineAcquisitionRouteInfo] = None
    cached: bool = False
    audit: AcquisitionAudit | None = None
    error_code: str | None = None
    # common fields
    elapsed_time: float = 0.0
    retries: int = 0
