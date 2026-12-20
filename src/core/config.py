"""Configuration management middleware.

Settings are loaded from layered YAML config first, then overridden by
environment variables. Nested domain models are constructed from flat fields
by a ``model_validator``.

    from src.core.config import get_config

    cfg = get_config()              # singleton
    cfg.llm.api_key                 # nested access (preferred)
    cfg.llm.model                   # "mimo-v2.5"
    cfg.reasoning.model             # "mimo-v2.5-pro"
    cfg.mineru.api_token            # MinerU API token
    cfg.postgresql.host             # PostgreSQL host

All configuration uses nested domain models. Flat fields are internal
implementation details populated by Pydantic Settings from YAML/env vars.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import quote, urlparse

from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from acmg_config_loader import load_backend_config_into_env

from src.utils.paths import REPO_ROOT


# ── Constants ───────────────────────────────────────────────────────────

PGVECTOR_DIMENSION: int = 1024
BACKEND_ROOT = REPO_ROOT
# Backend YAML config lives under deploy/backend/config.
CONFIG_ROOT = REPO_ROOT / "deploy" / "backend"


# Load YAML config on module import (before Settings instantiation)
load_backend_config_into_env(CONFIG_ROOT)


# ── Nested domain models ────────────────────────────────────────────────


class _BaseProviderConfig(BaseModel):
    """Shared fields and key-resolution for all provider configs."""

    api_key: str = ""
    api_keys: list[str] = Field(default_factory=list)

    @property
    def all_api_keys(self) -> list[str]:
        """Return all available API keys (deduplicated, preserving order)."""
        seen: set[str] = set()
        keys: list[str] = []
        for k in [*self.api_keys, self.api_key]:
            k = k.strip()
            if k and k not in seen:
                seen.add(k)
                keys.append(k)
        return keys


class LLMConfig(_BaseProviderConfig):
    """Generic LLM (OpenAI-compatible)."""

    base_url: str = ""
    model: str = ""
    max_tokens: int = 8192
    # 0 disables the startup budget check for providers with unknown limits.
    context_window: int = 0
    timeout: int = 60
    temperature: float | None = None
    max_retries: int = 0


class ReasoningConfig(_BaseProviderConfig):
    """Expert reasoning agent (stronger reasoning model)."""

    model: str = ""
    reasoning_effort: str = "high"
    base_url: str = ""
    max_tokens: int = 8192
    context_window: int = 0
    timeout: int = 60
    temperature: float | None = None
    max_retries: int = 0


class ChatLLMConfig(_BaseProviderConfig):
    """Dedicated chat interaction LLM (lightweight, conversational)."""

    base_url: str = ""
    model: str = ""
    max_tokens: int = 4096
    context_window: int = 0
    timeout: int = 30
    temperature: float | None = 0.7
    max_retries: int = 0


class TranslationLLMConfig(_BaseProviderConfig):
    """Dedicated translation model (cross-lingual translation)."""

    base_url: str = ""
    model: str = "hy-mt3-pro"
    local_base_url: str = ""
    local_target_lang: str = "en"
    local_timeout: float = 60.0
    remote_base_url: str = ""
    remote_api_key: str = ""
    remote_api_keys: list[str] = Field(default_factory=list)
    remote_model: str = ""
    max_tokens: int = 2048
    context_window: int = 0
    timeout: int = 60
    self_review_input_budget: int = 24_000
    temperature: float | None = 0.0
    max_retries: int = 0

    @property
    def remote_all_api_keys(self) -> list[str]:
        """Return all available remote API keys (deduplicated, preserving order)."""
        seen: set[str] = set()
        keys: list[str] = []
        for k in [*self.remote_api_keys, self.remote_api_key]:
            k = k.strip()
            if k and k not in seen:
                seen.add(k)
                keys.append(k)
        return keys


class EmbeddingConfig(_BaseProviderConfig):
    """Embedding model with optional remote fallback.

    api_style: "openai" (OpenAI-compatible /v1/embeddings) or
               "simple" (POST /embed with {"texts": […]}, no auth).
    """

    base_url: str = ""
    model: str = "BAAI/bge-m3"
    dimension: int = 1024
    batch_size: int = 10
    api_style: str = "openai"
    remote_base_url: str = ""
    remote_api_key: str = ""
    remote_api_keys: list[str] = Field(default_factory=list)
    remote_model: str = ""

    @property
    def remote_all_api_keys(self) -> list[str]:
        """Return all available remote API keys (deduplicated, preserving order)."""
        seen: set[str] = set()
        keys: list[str] = []
        for k in [*self.remote_api_keys, self.remote_api_key]:
            k = k.strip()
            if k and k not in seen:
                seen.add(k)
                keys.append(k)
        return keys


class RerankConfig(_BaseProviderConfig):
    """Rerank model with optional remote fallback.

    api_style: "openai" (OpenAI-compatible /v1/rerank) or
               "simple" (POST /rerank, no model param, no auth).
    """

    base_url: str = ""
    model: str = "BAAI/bge-reranker-v2-m3"
    top_k: int = 10
    score_threshold: float = 0.7
    api_style: str = "openai"
    remote_base_url: str = ""
    remote_api_key: str = ""
    remote_api_keys: list[str] = Field(default_factory=list)
    remote_model: str = ""

    @property
    def remote_all_api_keys(self) -> list[str]:
        """Return all available remote API keys (deduplicated, preserving order)."""
        seen: set[str] = set()
        keys: list[str] = []
        for k in [*self.remote_api_keys, self.remote_api_key]:
            k = k.strip()
            if k and k not in seen:
                seen.add(k)
                keys.append(k)
        return keys


class MinerUConfig(BaseModel):
    """MinerU document parsing service."""

    max_file_size_mb: int = 100


class ParseDocumentConfig(BaseModel):
    """Parse document module configuration (remote MinerU only)."""

    mineru_remote_poll_interval: float = 2.0
    mineru_remote_max_poll_attempts: int = 150


class RedisConfig(BaseModel):
    """Redis connection."""

    host: str = "localhost"
    port: int = 6379
    password: str = ""
    db: int = 0
    max_connections: int = 20


class PipelineMemoryConfig(BaseModel):
    """ReMe external knowledge service (optional, disabled by default).

    ReMe runs as a separate process/container; the backend only calls its HTTP
    contract.  An empty URL or ``enabled=False`` yields an inert client.
    """

    enabled: bool = False
    url: str = ""
    api_key: str = ""
    timeout: float = 0.8
    top_k: int = 5


class PipelineConfig(BaseModel):
    """Pipeline runtime behavior switches."""

    cache_enabled: bool = False
    dedup_enabled: bool = False
    memory: PipelineMemoryConfig = Field(default_factory=PipelineMemoryConfig)


class PostgreSQLConfig(BaseModel):
    """PostgreSQL connection."""

    host: str = "127.0.0.1"
    port: int = 5432
    db: str = "lingua_seeker"
    schema_: str = "lingua_seeker"
    user: str = ""
    password: str = ""
    pool_size: int = 20
    max_overflow: int = 30


class WebSearchConfig(BaseModel):
    """Web search provider configuration (adapter-based: Firecrawl or Tavily)."""

    firecrawl_api_key: str = ""  # Firecrawl API key
    base_url: str = "https://api.firecrawl.dev"
    timeout: int = 30
    max_results: int = 10
    tavily_api_key: str = ""  # Tavily API key (tvly-...)
    tavily_search_depth: str = "basic"  # "basic" or "advanced"
    serpapi_api_key: str = ""  # SerpApi API key
    serpapi_engine: str = "google"  # "google", "google_scholar", "bing", etc.


# Domains that bypass the proxy and connect directly.
# "cn" matches all *.cn and *.com.cn / *.ac.cn / *.edu.cn / etc.
_DEFAULT_NO_PROXY = "cn,ncbi.nlm.nih.gov,nlm.nih.gov,unpaywall.org,localhost,127.0.0.1"


class LoggingConfig(BaseModel):
    """Logging sink levels.

    file_level: minimum level written to the loguru file sink
                (logs/YYYY-MM-DD/HHmmss.log). Valid loguru level
                names: TRACE, DEBUG, INFO, SUCCESS, WARNING, ERROR, CRITICAL.
    """

    file_level: str = "WARNING"


class NetworkConfig(BaseModel):
    """Outbound HTTP proxy with per-domain bypass.

    ``proxy`` is the proxy URL for international sites (e.g.
    ``http://127.0.0.1:7890`` or ``socks5://127.0.0.1:7891``).

    ``no_proxy`` is a comma-separated list of domain suffixes that should
    bypass the proxy and connect directly (mainland China sites).
    """

    proxy: str = ""
    no_proxy: str = _DEFAULT_NO_PROXY

    def resolve_proxy_for_url(self, url: str) -> str | None:
        """Return the proxy URL to use for *url*, or ``None`` for direct."""
        if not self.proxy:
            return None
        hostname = urlparse(url).hostname or ""
        if not hostname:
            return None
        for domain in self.no_proxy.split(","):
            domain = domain.strip().lower()
            if not domain:
                continue
            if hostname == domain or hostname.endswith("." + domain):
                return None
        return self.proxy


class GraphRagConfig(BaseModel):
    """GraphRAG feature flags for extraction context augmentation."""

    enabled: bool = False
    hops: int = 2
    mode: str = "full"  # "terminology_only" or "full"


class McpServerConfig(BaseModel):
    """One external MCP server used instead of a direct service client.

    ``transport`` selects the connection: ``streamable_http``/``sse`` use
    ``url``; ``stdio`` launches ``command`` (shell-like string, parsed with
    ``shlex``) and inherits the backend environment.
    """

    enabled: bool = False
    transport: str = "streamable_http"
    url: str = ""
    command: str = ""
    tool: str = ""
    timeout: float = 300.0


class McpConfig(BaseModel):
    """External MCP servers (literature acquisition, MinerU parsing, HPO, screening)."""

    literature: McpServerConfig = Field(default_factory=McpServerConfig)
    mineru: McpServerConfig = Field(default_factory=McpServerConfig)
    hpocr: McpServerConfig = Field(default_factory=McpServerConfig)
    variant_case: McpServerConfig = Field(default_factory=McpServerConfig)


class ScreeningConfig(BaseModel):
    """Literature screening through the variant-case DORA classifier.

    A document is accepted only when every required head is positive: the
    ``case`` head (case report / case series) and the ``variant`` head
    (reports a concrete genetic variant).
    """

    enabled: bool = False
    require_case: bool = True
    require_variant: bool = True
    max_pages: int = 8
    max_chars: int = 12000


# ── Root settings ────────────────────────────────────────────────────────


def _validate_llm_budget(
    name: str,
    *,
    context_window: int,
    max_tokens: int,
    input_budget: int = 0,
) -> None:
    """Reject provider budgets that cannot fit in the declared context window.

    ``context_window <= 0`` means the provider limit is unknown or unbounded,
    so validation is skipped. Input and output share one context window; a
    request that exceeds it would fail mid-run with a provider 400.
    """
    if context_window <= 0:
        return
    if max_tokens <= 0:
        raise ValueError(f"{name}_MAX_TOKENS must be positive")
    if input_budget < 0:
        raise ValueError(f"{name} input budget must be non-negative")
    required = max_tokens + input_budget
    if required > context_window:
        raise ValueError(
            f"{name} budget {required} (input {input_budget} + output {max_tokens}) "
            f"exceeds CONTEXT_WINDOW={context_window}"
        )


class Settings(BaseSettings):
    """Root configuration.  Loaded once from layered YAML config and env vars.

    Flat ``llm_*`` / ``mt_*`` / … fields are populated automatically by
    pydantic-settings.  The nested domain models (``self.llm``, ``self.mt``, …)
    are constructed from those flat fields by ``_build_nested``.
    """

    model_config = SettingsConfigDict(
        case_sensitive=False,
        extra="ignore",
    )

    # ── Top-level app config ─────────────────────────────────────────────

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    environment: str = "development"
    debug: bool = False
    # "postgres" uses the configured database; "memory" runs the lifecycle in
    # process so the API and pipeline work without a database service.
    persistence_backend: Literal["postgres", "memory"] = "postgres"
    # Parser/pipeline identity written to every fact-chain provenance column
    # (document_blocks, clinical_events, source_conflicts). Format "major.minor.patch".
    pipeline_version: str = "1.0.0"
    # Fact-chain field registry. "v1" keeps the original six fields; "v2" adds the
    # seventeen clinical fields (age, duration, laboratory, treatment, ACMG ...).
    # Rollback: set FACT_CHAIN_FIELD_REGISTRY=v1 and restart Phase 3/4 workers.
    fact_chain_field_registry: Literal["v1", "v2"] = "v2"
    # Let deterministic rules skip the model for windows they already cover.
    # Off by default: a v1 registry still expects phenotypes from the model.
    fact_chain_rule_short_circuit: bool = False
    api_key: str = ""  # X-API-Key for route auth; empty = disabled (insecure)
    session_signing_key: str = ""  # Only non-production sessions may fall back to api_key

    # ── Preferred fast LLM flat fields (FAST_LLM_*) ────────────────────

    fast_llm_api_key: str = ""
    fast_llm_api_keys: list[str] = Field(default_factory=list)
    fast_llm_base_url: str = ""
    fast_llm_model: str = ""
    fast_llm_temperature: float | None = None
    fast_llm_max_tokens: int = 8192
    fast_llm_context_window: int = 0
    fast_llm_timeout: int = 0
    fast_llm_max_retries: int = 0

    # ── Preferred reasoning LLM flat fields (REASONING_LLM_*) ──────────

    reasoning_llm_api_key: str = ""
    reasoning_llm_api_keys: list[str] = Field(default_factory=list)
    reasoning_llm_model: str = ""
    reasoning_llm_reasoning_effort: str = ""
    reasoning_llm_base_url: str = ""
    reasoning_llm_temperature: float | None = None
    reasoning_llm_max_tokens: int = 8192
    reasoning_llm_context_window: int = 0
    reasoning_llm_timeout: int = 0
    reasoning_llm_max_retries: int = 0

    # ── Chat interaction LLM flat fields (CHAT_LLM_*) ──────────────────

    chat_llm_api_key: str = ""
    chat_llm_api_keys: list[str] = Field(default_factory=list)
    chat_llm_model: str = ""
    chat_llm_base_url: str = ""
    chat_llm_temperature: float | None = None
    chat_llm_max_tokens: int = 4096
    chat_llm_context_window: int = 0
    chat_llm_timeout: int = 0
    chat_llm_max_retries: int = 0

    # ── Translation LLM flat fields (TRANSLATION_LLM_*) ────────────────

    translation_llm_api_key: str = ""
    translation_llm_api_keys: list[str] = Field(default_factory=list)
    translation_llm_model: str = "hy-mt3-pro"
    translation_llm_base_url: str = ""
    translation_llm_local_base_url: str = ""
    translation_llm_local_target_lang: str = "en"
    translation_llm_local_timeout: float = 60.0
    translation_llm_remote_base_url: str = ""
    translation_llm_remote_api_key: str = ""
    translation_llm_remote_api_keys: list[str] = Field(default_factory=list)
    translation_llm_remote_model: str = ""
    translation_llm_max_tokens: int = 2048
    translation_llm_context_window: int = 0
    translation_llm_timeout: int = 120
    translation_llm_self_review_input_budget: int = 24_000
    translation_llm_temperature: float | None = None
    translation_llm_max_retries: int = 0

    # ── Embedding flat fields (EMBEDDING_*) ──────────────────────────────

    embedding_base_url: str = ""
    embedding_model: str = "BAAI/bge-m3"
    embedding_dimension: int = 1024
    embedding_batch_size: int = 10
    embedding_api_style: str = "openai"
    embedding_remote_base_url: str = ""
    embedding_remote_api_key: str = ""
    embedding_remote_api_keys: list[str] = Field(default_factory=list)
    embedding_remote_model: str = ""

    # ── Rerank flat fields (RERANK_*) ────────────────────────────────────

    rerank_base_url: str = ""
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    rerank_top_k: int = 10
    rerank_score_threshold: float = 0.7
    rerank_api_style: str = "openai"
    rerank_remote_base_url: str = ""
    rerank_remote_api_key: str = ""
    rerank_remote_api_keys: list[str] = Field(default_factory=list)
    rerank_remote_model: str = ""

    # ── MinerU flat fields (MINERU_*) ────────────────────────────────────

    mineru_api_token: str = ""
    mineru_max_file_size_mb: int = 100

    # ── Parse Document flat fields (MINERU_REMOTE_*) ──────────────────

    mineru_remote_poll_interval: float = 2.0
    mineru_remote_max_poll_attempts: int = 150

    # ── Inference Service flat fields (INFERENCE_*) ──────────────────

    inference_api_key: str = ""  # API key for authenticating with inference service containers

    # ── Redis flat fields (REDIS_*) ──────────────────────────────────────

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""
    redis_db: int = 0
    redis_max_connections: int = 20

    # ── Pipeline runtime behavior flat fields (PIPELINE_*) ───────────────

    pipeline_cache_enabled: bool | None = None
    pipeline_dedup_enabled: bool | None = None
    pipeline_memory_enabled: bool = False
    pipeline_memory_url: str = ""
    pipeline_memory_api_key: str = ""
    pipeline_memory_timeout: float = 0.8
    pipeline_memory_top_k: int = 5

    # ── Dispatcher / heartbeat I/O tuning (DISPATCHER_*, PIPELINE_HEARTBEAT_*) ──

    dispatcher_poll_interval: float = 2.0
    dispatcher_idle_max_interval: float = 30.0
    pipeline_heartbeat_interval: float = 15.0

    # ── PostgreSQL flat fields (POSTGRES_*) ──────────────────────────────

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_db: str = "lingua_seeker"
    postgres_schema: str = "lingua_seeker"
    postgres_user: str = ""
    postgres_password: str = ""
    postgres_pool_size: int = 20
    postgres_max_overflow: int = 30
    pgvector_enabled: bool = True

    # ── GraphRAG flat fields (GRAPH_RAG_*) ──────────────────────────────

    graph_rag_enabled: bool = False
    graph_rag_hops: int = 2
    graph_rag_mode: str = "full"  # "terminology_only" or "full"

    # ── Web Search flat fields (WEB_SEARCH_*) ───────────────────────────

    web_search_firecrawl_api_key: str = ""
    web_search_base_url: str = "https://api.firecrawl.dev"
    web_search_timeout: int = 30
    web_search_max_results: int = 10
    web_search_tavily_api_key: str = ""
    web_search_tavily_search_depth: str = "basic"
    web_search_serpapi_api_key: str = ""
    web_search_serpapi_engine: str = "google"
    serpapi_api_key: str = ""  # SerpApi API key
    serpapi_engine: str = "google"  # "google", "google_scholar", "bing", etc.

    # ── Logging flat fields (LOGGING_*) ─────────────────────────────────

    logging_file_level: str = "WARNING"

    # ── Network / proxy flat fields (NETWORK_*) ─────────────────────────

    network_proxy: str = ""
    network_no_proxy: str = _DEFAULT_NO_PROXY

    # ── External MCP servers flat fields (MCP_<SERVER>_*) ───────────────

    mcp_literature_enabled: bool = False
    mcp_literature_transport: str = "streamable_http"
    mcp_literature_url: str = ""
    mcp_literature_command: str = ""
    mcp_literature_tool: str = "search_literature"
    mcp_literature_timeout: float = 300.0

    mcp_mineru_enabled: bool = False
    mcp_mineru_transport: str = "streamable_http"
    mcp_mineru_url: str = ""
    mcp_mineru_command: str = ""
    mcp_mineru_tool: str = "parse_documents"
    mcp_mineru_timeout: float = 600.0

    mcp_hpocr_enabled: bool = False
    mcp_hpocr_transport: str = "streamable_http"
    mcp_hpocr_url: str = ""
    mcp_hpocr_command: str = ""
    mcp_hpocr_tool: str = "annotate"
    mcp_hpocr_timeout: float = 60.0

    mcp_variant_case_enabled: bool = False
    mcp_variant_case_transport: str = "streamable_http"
    mcp_variant_case_url: str = ""
    mcp_variant_case_command: str = ""
    mcp_variant_case_tool: str = "classify_documents"
    mcp_variant_case_timeout: float = 120.0

    screening_enabled: bool = False
    screening_require_case: bool = True
    screening_require_variant: bool = True
    screening_max_pages: int = 8
    screening_max_chars: int = 12000

    # ── Nested domain models (populated by validator) ────────────────────

    llm: LLMConfig = Field(default_factory=LLMConfig, exclude=True)
    reasoning: ReasoningConfig = Field(default_factory=ReasoningConfig, exclude=True)
    chat: ChatLLMConfig = Field(default_factory=ChatLLMConfig, exclude=True)
    translation: TranslationLLMConfig = Field(default_factory=TranslationLLMConfig, exclude=True)
    embedding: EmbeddingConfig = Field(default_factory=EmbeddingConfig, exclude=True)
    rerank: RerankConfig = Field(default_factory=RerankConfig, exclude=True)
    mineru: MinerUConfig = Field(default_factory=MinerUConfig, exclude=True)
    parse_document: ParseDocumentConfig = Field(default_factory=ParseDocumentConfig, exclude=True)
    redis: RedisConfig = Field(default_factory=RedisConfig, exclude=True)
    pipeline: PipelineConfig = Field(default_factory=PipelineConfig, exclude=True)
    postgresql: PostgreSQLConfig = Field(default_factory=PostgreSQLConfig, exclude=True)
    graph_rag: GraphRagConfig = Field(default_factory=GraphRagConfig, exclude=True)
    web_search: WebSearchConfig = Field(default_factory=WebSearchConfig, exclude=True)
    network: NetworkConfig = Field(default_factory=NetworkConfig, exclude=True)
    mcp: McpConfig = Field(default_factory=McpConfig, exclude=True)
    screening: ScreeningConfig = Field(default_factory=ScreeningConfig, exclude=True)
    logging: LoggingConfig = Field(default_factory=LoggingConfig, exclude=True)

    # ── Build nested models from flat fields ─────────────────────────────

    @model_validator(mode="after")
    def _build_nested(self) -> Settings:
        """Construct nested domain models from the flat env-var fields."""
        if self.embedding_dimension != PGVECTOR_DIMENSION:
            raise ValueError(
                f"EMBEDDING_DIMENSION={self.embedding_dimension} does not match "
                f"pgvector column dimension {PGVECTOR_DIMENSION}. "
                f"Set EMBEDDING_DIMENSION={PGVECTOR_DIMENSION} or update the migration."
            )

        self.llm = LLMConfig(
            api_key=self.fast_llm_api_key,
            api_keys=self.fast_llm_api_keys,
            base_url=self.fast_llm_base_url,
            model=self.fast_llm_model,
            max_tokens=self.fast_llm_max_tokens,
            context_window=self.fast_llm_context_window,
            timeout=self.fast_llm_timeout,
            temperature=self.fast_llm_temperature,
            max_retries=self.fast_llm_max_retries,
        )
        self.reasoning = ReasoningConfig(
            api_key=self.reasoning_llm_api_key,
            api_keys=self.reasoning_llm_api_keys,
            model=self.reasoning_llm_model,
            reasoning_effort=self.reasoning_llm_reasoning_effort,
            base_url=self.reasoning_llm_base_url,
            max_tokens=self.reasoning_llm_max_tokens,
            context_window=self.reasoning_llm_context_window,
            timeout=self.reasoning_llm_timeout,
            temperature=self.reasoning_llm_temperature,
            max_retries=self.reasoning_llm_max_retries,
        )
        self.chat = ChatLLMConfig(
            api_key=self.chat_llm_api_key,
            api_keys=self.chat_llm_api_keys,
            base_url=self.chat_llm_base_url,
            model=self.chat_llm_model,
            max_tokens=self.chat_llm_max_tokens,
            context_window=self.chat_llm_context_window,
            timeout=self.chat_llm_timeout,
            temperature=self.chat_llm_temperature,
            max_retries=self.chat_llm_max_retries,
        )
        self.translation = TranslationLLMConfig(
            api_key=self.translation_llm_api_key,
            api_keys=self.translation_llm_api_keys,
            base_url=self.translation_llm_base_url,
            model=self.translation_llm_model,
            local_base_url=self.translation_llm_local_base_url,
            local_target_lang=self.translation_llm_local_target_lang,
            local_timeout=self.translation_llm_local_timeout,
            remote_base_url=self.translation_llm_remote_base_url,
            remote_api_key=self.translation_llm_remote_api_key,
            remote_api_keys=self.translation_llm_remote_api_keys,
            remote_model=self.translation_llm_remote_model,
            max_tokens=self.translation_llm_max_tokens,
            context_window=self.translation_llm_context_window,
            timeout=self.translation_llm_timeout,
            self_review_input_budget=self.translation_llm_self_review_input_budget,
            temperature=self.translation_llm_temperature,
            max_retries=self.translation_llm_max_retries,
        )
        self.embedding = EmbeddingConfig(
            base_url=self.embedding_base_url,
            api_key=self.inference_api_key,
            model=self.embedding_model,
            dimension=self.embedding_dimension,
            batch_size=self.embedding_batch_size,
            api_style=self.embedding_api_style,
            remote_base_url=self.embedding_remote_base_url,
            remote_api_key=self.embedding_remote_api_key,
            remote_api_keys=self.embedding_remote_api_keys,
            remote_model=self.embedding_remote_model,
        )

        self.rerank = RerankConfig(
            base_url=self.rerank_base_url,
            api_key=self.inference_api_key,
            model=self.rerank_model,
            top_k=self.rerank_top_k,
            score_threshold=self.rerank_score_threshold,
            api_style=self.rerank_api_style,
            remote_base_url=self.rerank_remote_base_url,
            remote_api_key=self.rerank_remote_api_key,
            remote_api_keys=self.rerank_remote_api_keys,
            remote_model=self.rerank_remote_model,
        )

        self.mineru = MinerUConfig(
            max_file_size_mb=self.mineru_max_file_size_mb,
        )
        self.parse_document = ParseDocumentConfig(
            mineru_remote_poll_interval=self.mineru_remote_poll_interval,
            mineru_remote_max_poll_attempts=self.mineru_remote_max_poll_attempts,
        )
        self.redis = RedisConfig(
            host=self.redis_host,
            port=self.redis_port,
            password=self.redis_password,
            db=self.redis_db,
            max_connections=self.redis_max_connections,
        )
        self.logging = LoggingConfig(
            file_level=self.logging_file_level,
        )
        production_like = not self.is_development
        self.pipeline = PipelineConfig(
            cache_enabled=production_like if self.pipeline_cache_enabled is None else self.pipeline_cache_enabled,
            dedup_enabled=production_like if self.pipeline_dedup_enabled is None else self.pipeline_dedup_enabled,
            memory=PipelineMemoryConfig(
                enabled=self.pipeline_memory_enabled,
                url=self.pipeline_memory_url,
                api_key=self.pipeline_memory_api_key,
                timeout=self.pipeline_memory_timeout,
                top_k=self.pipeline_memory_top_k,
            ),
        )
        self.postgresql = PostgreSQLConfig(
            host=self.postgres_host,
            port=self.postgres_port,
            db=self.postgres_db,
            schema_=self.postgres_schema,
            user=self.postgres_user,
            password=self.postgres_password,
            pool_size=self.postgres_pool_size,
            max_overflow=self.postgres_max_overflow,
        )
        self.graph_rag = GraphRagConfig(
            enabled=self.graph_rag_enabled,
            hops=self.graph_rag_hops,
            mode=self.graph_rag_mode,
        )
        self.web_search = WebSearchConfig(
            firecrawl_api_key=self.web_search_firecrawl_api_key,
            base_url=self.web_search_base_url,
            timeout=self.web_search_timeout,
            max_results=self.web_search_max_results,
            tavily_api_key=self.web_search_tavily_api_key,
            tavily_search_depth=self.web_search_tavily_search_depth,
            serpapi_api_key=self.web_search_serpapi_api_key,
            serpapi_engine=self.web_search_serpapi_engine,
        )
        self.network = NetworkConfig(
            proxy=self.network_proxy,
            no_proxy=self.network_no_proxy,
        )
        self.mcp = McpConfig(
            literature=McpServerConfig(
                enabled=self.mcp_literature_enabled,
                transport=self.mcp_literature_transport,
                url=self.mcp_literature_url,
                command=self.mcp_literature_command,
                tool=self.mcp_literature_tool,
                timeout=self.mcp_literature_timeout,
            ),
            mineru=McpServerConfig(
                enabled=self.mcp_mineru_enabled,
                transport=self.mcp_mineru_transport,
                url=self.mcp_mineru_url,
                command=self.mcp_mineru_command,
                tool=self.mcp_mineru_tool,
                timeout=self.mcp_mineru_timeout,
            ),
            hpocr=McpServerConfig(
                enabled=self.mcp_hpocr_enabled,
                transport=self.mcp_hpocr_transport,
                url=self.mcp_hpocr_url,
                command=self.mcp_hpocr_command,
                tool=self.mcp_hpocr_tool,
                timeout=self.mcp_hpocr_timeout,
            ),
            variant_case=McpServerConfig(
                enabled=self.mcp_variant_case_enabled,
                transport=self.mcp_variant_case_transport,
                url=self.mcp_variant_case_url,
                command=self.mcp_variant_case_command,
                tool=self.mcp_variant_case_tool,
                timeout=self.mcp_variant_case_timeout,
            ),
        )
        self.screening = ScreeningConfig(
            enabled=self.screening_enabled,
            require_case=self.screening_require_case,
            require_variant=self.screening_require_variant,
            max_pages=self.screening_max_pages,
            max_chars=self.screening_max_chars,
        )

        _validate_llm_budget(
            "FAST_LLM",
            context_window=self.llm.context_window,
            max_tokens=self.llm.max_tokens,
        )
        _validate_llm_budget(
            "REASONING_LLM",
            context_window=self.reasoning.context_window,
            max_tokens=self.reasoning.max_tokens,
        )
        _validate_llm_budget(
            "CHAT_LLM",
            context_window=self.chat.context_window,
            max_tokens=self.chat.max_tokens,
        )
        _validate_llm_budget(
            "TRANSLATION_LLM",
            context_window=self.translation.context_window,
            max_tokens=self.translation.max_tokens,
            input_budget=self.translation.self_review_input_budget,
        )

        if self.is_production and not self.api_key.strip():
            raise ValueError("API_KEY must be set when ENVIRONMENT=production")

        if self.is_production and (
            not self.session_signing_key.strip() or self.session_signing_key.strip() == self.api_key.strip()
        ):
            raise ValueError("SESSION_SIGNING_KEY must be set and distinct from API_KEY in production")

        if self.is_production and not self.redis.password.strip():
            raise ValueError("REDIS_PASSWORD must be set when ENVIRONMENT=production")

        return self

    # ── Derived helpers ──────────────────────────────────────────────────

    @property
    def cors_origins_list(self) -> list[str]:
        raw = self.cors_origins.strip()
        if raw == "*":
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def is_development(self) -> bool:
        return self.environment.lower() == "development"

    @property
    def postgresql_dsn(self) -> str:
        """Return the async SQLAlchemy PostgreSQL DSN."""
        userinfo = ""
        if self.postgresql.user:
            userinfo = quote(self.postgresql.user, safe="")
            if self.postgresql.password:
                userinfo = f"{userinfo}:{quote(self.postgresql.password, safe='')}"
            userinfo = f"{userinfo}@"

        database = quote(self.postgresql.db, safe="")
        return f"postgresql+asyncpg://{userinfo}{self.postgresql.host}:{self.postgresql.port}/{database}"


# ── Singleton & FastAPI dependency ───────────────────────────────────────


@lru_cache(maxsize=1)
def get_config() -> Settings:
    """Return the global Settings singleton (created once, cached forever)."""
    return Settings()
