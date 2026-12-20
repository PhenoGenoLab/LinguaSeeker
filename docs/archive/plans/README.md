# 归档实施计划索引

> 已完成、已合并或被取代的实施计划（2026-05 至 2026-12）。
> 2026-12-08 精简：计划正文中超过 25 行的代码/补丁块折叠为一行占位（保留首行），完整原文见 git 历史；
> 计划的目标、任务分解与结论保持不变。

| 日期 | 计划 | 状态 | 目标（首句） |
|---|---|---|---|
| — | [PRD — LinguaSeeker](PRD.md) | completed | 早期产品需求文档（四阶段证据基础设施） |
| 2026-05-05 | [Rust I/O Literature Gateway Implementation Plan](2026-05-05-rust-io-literature-gateway.md) | archived | Build a PyO3 native module (`rust_io.literature`) that replaces Python concurrent HTTP fetching with Rust reqwest + tokio. The module handle |
| 2026-05-06 | [Literature Acquisition Module Implementation Plan](2026-05-06-literature-acquisition.md) | archived | Build a layered, modular literature acquisition module that delegates HTTP I/O to `rust_io.literature` and keeps business logic in Python. |
| 2026-05-07 | [files-io Module Implementation Plan](2026-05-07-files-io-module.md) | archived | Build a PyO3 native extension (`files_io`) providing unified local + S3 file I/O, folder compress/extract, parallel batch operations, and ha |
| 2026-05-07 | [Selectolax Migration Plan](2026-05-07-selectolax-migration.md) | archived | Replace BeautifulSoup with selectolax (Rust-backed HTML parser) across the entire backend, removing the beautifulsoup4 dependency. |
| 2026-05-07 | [User Upload Implementation Plan](2026-05-07-user-upload.md) | archived | Implement file upload module at `src/core/ingest_and_digitize_data/user_upload/` supporting PDF upload with file validation, hash computatio |
| 2026-05-08 | [rust-io Facade Refactor Implementation Plan](2026-05-08-rust-io-facade-refactor.md) | archived | Consolidate `files-io` and `literature-io` as Rust library dependencies of `rust-io`, making `rust-io` the single PyO3 entry point that `src |
| 2026-05-09 | [Parse Document Module Implementation Plan](2026-05-09-parse-document-module.md) | archived | 实现 PDF 文档解析模块，将 PDF 转换为结构化数据 + Markdown 格式，支持 MinerU (主) 和 PaddleOCR (备) 双引擎自动降级。 |
| 2026-05-09 | [Rename literature-io to http-io + Add MinerU API Support](2026-05-09-rename-literature-io-to-http-io-and-add-mineru.md) | archived | Rename the `literature-io` Rust crate to `http-io` (reflecting its role as the HTTP/web I/O layer) and add MinerU document parsing API suppo |
| 2026-05-11 | [MinerU VLM + vllm 全量迁移 Implementation Plan](2026-05-11-mineru-vlm-vllm-migration.md) | completed | 将 model-server 的所有推理后端（Embedding / Rerank / LLM）统一迁移到 vllm，并新增 MinerU2.5-Pro-2604-1.2B VLM 服务，提供 OpenAI 兼容的多模态 `/v1/chat/completions` 端点。 |
| 2026-05-11 | [net-io MinerU Local File Upload Implementation Plan](2026-05-11-net-io-mineru-local-upload.md) | completed | Add a MinerU local-file upload interface to `net-io` so Python callers can request MinerU upload URLs, upload local files, and receive the r |
| 2026-05-11 | [parse_document Integration Test Plan](2026-05-11-parse-document-integration-test.md) | completed | Write a real integration test for the `parse_document` module that parses all 9 PDFs from `backend/downloads/` (excluding `v1.1/`) using bot |
| 2026-05-11 | [Translation & Formatting Module Implementation Plan](2026-05-11-translation-formatting-module.md) | implemented | Implement a modular, layered translation and formatting pipeline that normalizes upstream `ParseResult` documents (any language) into author |
| 2026-05-12 | [MinerU2.5-Pro vllm Local Deployment Plan](2026-05-12-mineru-vllm-local-deployment.md) | completed | Replace PaddleOCR with MinerU2.5-Pro-2604-1.2B as the sole document parsing engine, using vllm for local GPU inference via the model-server. |
| 2026-05-12 | [Parse Document Module Refactor Implementation Plan](2026-05-12-parse-document-refactor.md) | completed | Refactor the `parse_document` module into two sub-modules (MinerU-remote and MinerU-local) with an orchestrator pattern, shared utilities, a |
| 2026-05-14 | [Cross-Lingual Document Persistence Implementation Plan](2026-05-14-cross-lingual-persistence.md) | completed | Persist original/translated markdown documents and associated images from the cross-lingual module to local storage, and expose a typed outp |
| 2026-05-14 | [Evidence Extraction Design](2026-05-14-evidence-extraction-design.md) | completed | — |
| 2026-05-14 | [Evidence Extraction Implementation Plan](2026-05-14-evidence-extraction.md) | completed | Build a reusable track-agnostic evidence extraction module that extracts GDV/ACMG evidence items and evidence chains from one upstream-forma |
| 2026-05-14 | [Parse Document Image Extraction Implementation Plan](2026-05-14-parse-document-image-extraction.md) | completed | Extract and persist images from MinerU-parsed documents so downstream phases can use figure content for evidence extraction. |
| 2026-05-15 | [Fix Translation Quality: Image References & Structure Preservation](2026-05-15-fix-translation-quality.md) | completed | Fix two translation quality bugs: (1) image references `![]()` 指向 images/xxx.jpg being stripped during translation, (2) outline structure diverg |
| 2026-05-15 | [Fix Translation Token Limit & MinerU Parsing](2026-05-15-fix-translation-token-limit.md) | completed | Fix `MultiStageTranslator` so all pipeline stages handle documents exceeding qwen-mt-flash's 8192 token limit, and ensure MinerU parsing wor |
| 2026-05-15 | [MinerU Local Batch Upload Implementation Plan](2026-05-15-mineru-local-batch-upload.md) | completed | Add a typed backend parse-document API that uploads local files through MinerU v4 batch upload, polls batch results, and converts completed  |
| 2026-05-16 | [Evidence Extraction Output E2E Implementation Plan](2026-05-16-evidence-extraction-output-e2e.md) | completed | Add a real-LLM end-to-end test that runs `extract_evidence` over parsed `backend/output/**/original.md` and `translated.md` document tracks. |
| 2026-05-17 | [Persistence JSON Optimization Implementation Plan](2026-05-17-persistence-json-optimization.md) | completed | Replace flat `.md` persistence files with structured JSON files that preserve block-level document structure (titles, paragraphs, images, ta |
| 2026-05-18 | [Database Architecture Design](2026-05-18-database-design.md) | completed | — |
| 2026-05-18 | [Database Implementation Plan](2026-05-18-database-implementation-plan.md) | completed | Build the MVP database layer for LinguaSeeker with normalized PostgreSQL persistence, Redis read caching, Alembic migrations, async SQLAlche |
| 2026-05-21 | [Cross-Lingual Module Refactor Plan](2026-05-21-cross-lingual-refactor.md) | archived | Break the 1640-line `translator.py` god object and 664-line `validator.py` into focused modules — separating LLM client management, prompt t |
| 2026-05-22 | [Extract Evidence Quality Gates Implementation Plan](2026-05-22-extract-evidence-quality-gates.md) | completed | Make evidence extraction outputs safe for downstream ACMG scoring by normalizing field coverage, separating OCR/source gaps from true absenc |
| 2026-05-23 | [Block-Aware Evidence Extraction Implementation Plan](2026-05-23-block-aware-evidence-extraction.md) | planned | Refactor single-literature evidence extraction so it preserves upstream block structure, grounds evidence by block-aware rules, and assemble |
| 2026-05-25 | [pgvector Vector Database Implementation Plan](2026-05-25-pgvector-vector-database.md) | archived | Add pgvector vector database for Phase 3 entity standardization — semantic similarity search as optional fallback when deterministic termino |
| 2026-05-25 | [Phase 3 Entity Standardization Design](2026-05-25-phase-3-standardization-design.md) | completed | — |
| 2026-05-25 | [Phase 3 Entity Standardization Implementation Plan](2026-05-25-phase-3-standardization.md) | completed | Build the Phase 3 MVP that imports local biomedical terminology resources, standardizes Phase 2 evidence entities, and persists standardized |
| 2026-05-25 | [Standardization Precise And Similarity Matching Implementation Plan](2026-05-25-standardization-precise-similarity-match.md) | planned | Split Phase 3 entity standardization into precise matching and similarity matching submodules, with semantic matching backed by model-server |
| 2026-05-26 | [Extract Evidence Long Document Chunking Implementation Plan](2026-05-26-extract-evidence-long-document-chunking.md) | planned | Add token-budgeted chunking to evidence extraction so long biomedical papers are scanned and extracted without overflowing the LLM context w |
| 2026-05-26 | [Standardize Entities: Audit Output & Match Fixes Implementation Plan](2026-05-26-standardize-entities-audit-and-match-fixes.md) | completed | Fix Phase 3 entity standardization so that (a) output is auditable without DB access, (b) core biomedical entities (disease synonyms, varian |
| 2026-05-28 | [Phase 4: Evidence Visualization & Expert Feedback Loop Implementation Plan](2026-05-28-phase4-visualization-expert-loop.md) | planned | Implement the P0 expert review and feedback loop for Phase 4, enabling clinical experts to review extracted evidence, provide corrections, a |
| 2026-05-29 | [DAO Submodule Restructure Implementation Plan](2026-05-29-dao-submodule-restructure.md) | archived | Reorganize `backend/src/dao/` into storage-specific subdirectories (`postgresql/`, `redis/`, `minio/`) for clearer separation of concerns an |
| 2026-05-29 | [Pipeline Orchestrator Implementation Plan (v4 — Audit-Complete)](2026-05-29-pipeline-orchestrator.md) | archived | Build a LangGraph-based orchestrator that coordinates three phases of evidence processing with deterministic routing, crash recovery via Pos |
| 2026-05-29 | [Backend Utils Extraction Implementation Plan](2026-05-29-utils-extraction.md) | archived | Extract duplicated and cross-cutting utilities into backend/src/utils/ to eliminate code duplication and establish a stable home for reusabl |
| 2026-05-30 | [Backend Code Review Optimization Plan](2026-05-30-backend-optimization.md) | archived | Address 8 findings from the 2026-05-30 backend code review — fix sync I/O blocking, complete content injection path, remove dead code, fix p |
| 2026-05-30 | [Phase 2 Chunk-Level Parallelization — COMPLETED](2026-05-30-phase2-chunk-parallelization.md) | ✅ All tasks implemented and tested (2026 | Parallelize LLM chunk calls within each evidence extraction stage to reduce Phase 2 processing time by ~70-80% (combined with the already-co |
| 2026-05-30 | [Unified Backend Configuration & Monitoring Completion Report](2026-05-30-unified-config-monitoring.md) | completed | — |
| 2026-06-01 | [Backend Review Fixes Implementation Plan](2026-06-01-backend-review-fixes.md) | archived | Fix all critical and major issues found in the backend & database review — session commit bug, missing auth, SSE middleware conflict, state  |
| 2026-06-01 | [Backend Security & Architecture Fixes Implementation Plan](2026-06-01-backend-security-architecture-fixes.md) | completed | Fix critical security vulnerabilities and architectural issues identified in the backend code review. |
| 2026-06-01 | [Pipeline Benchmark 增强计划](2026-06-01-pipeline-benchmark.md) | completed | — |
| 2026-06-02 | [Backend Architecture Cleanup: Enforcing api→agents→core→dao Layering](2026-06-02-architecture-cleanup.md) | archived | Eliminate direct API→core dependencies, add Phase 4 agents layer, unify session factory/engine, merge redundant modules, and remove workarou |
| 2026-06-02 | [Online Acquisition Refactor: Separate Link Acquisition from Download](2026-06-02-online-acquisition-refactor.md) | completed | Refactor the online acquisition module to cleanly separate link acquisition (search + Firecrawl) from file download (API OA resolution + dir |
| 2026-06-02 | [Phase 3 Benchmark Coverage — Fix Relevance Scan for Case Reports](2026-06-02-phase3-benchmark-coverage.md) | Superceded by actual fixes applied 2026- | Fix the FAST model relevance scan so case reports are correctly classified as relevant, unblocking Phase 3 execution in the benchmark pipeli |
| 2026-06-04 | [Redis Connection Manager Implementation Plan](2026-06-04-redis-connection-manager.md) | completed | Add a centralized async Redis client singleton to `backend/src/dao/redis/`, matching the PostgreSQL `connection.py` + `wiring.py` lifecycle  |
| 2026-06-06 | [Ant Design X AI Chat Page](2026-06-06-antd-x-ai-chat.md) | archived | — |
| 2026-06-06 | [Backend Config Single Source Implementation Plan](2026-06-06-backend-config-single-source.md) | completed | Make `backend/config/` the only backend configuration data source while keeping Python code as typed loading and access layers. |
| 2026-06-06 | [Plan: ClinGen-based Layer 3 Pipeline Evaluation](2026-06-06-clingen-layer3-evaluation.md) | archived | — |
| 2026-06-06 | [Frontend Business Feature Architecture](2026-06-06-frontend-feature-architecture.md) | archived | — |
| 2026-06-06 | [Frontend Layered Configuration (Ansible Architecture)](2026-06-06-frontend-layered-config.md) | completed | — |
| 2026-06-06 | [Frontend MVP: Three Modules](2026-06-06-frontend-mvp-three-modules.md) | archived | — |
| 2026-06-07 | [Evidence Detail Traceability Highlights Implementation Plan](2026-06-07-evidence-detail-traceability-highlights.md) | archived | Add a clickable Evidence detail flow where each search result opens a detail page showing evidence-item distribution, original/translated ev |
| 2026-06-08 | [Bilingual Comparison UX Improvement — Implementation Plan](2026-06-08-bilingual-comparison-ux.md) | completed | Fix the poor original/translated evidence comparison UX by (1) making the extracted evidence value the visual anchor, (2) hardening highligh |
| 2026-06-08 | [Evidence Traceability Fix - Implementation Plan](2026-06-08-evidence-traceability-fix.md) | ✅ COMPLETED | — |
| 2026-06-08 | [Literature Profile Read Model Implementation Plan](2026-06-08-literature-profile-refactor.md) | archived | Add a `literature_profiles` table as a document-level aggregated read model, so the frontend queries one row per literature article instead  |
| 2026-06-08 | [Schema Hardening: Circular FK, Search Sync, and Index Fixes](2026-06-08-schema-hardening.md) | archived | Fix the circular FK between run/canonical evidence tables (including a functional bug where source_linker and chat_service always return emp |
| 2026-06-09 | [ACMG Evidence Normalization Fixes Implementation Plan](2026-06-09-acmg-evidence-normalization-fixes.md) | completed | Fix critical ACMG evidence extraction errors around HGVS fields, semantic age/evidence interpretation, duplicate facts, enum/value normaliza |
| 2026-06-09 | [Hide Empty English Translation Track Implementation Plan](2026-06-09-hide-empty-english-translation-track.md) | completed | Hide the empty `English translation` reader in the bilingual evidence detail view when the source document is already English and no transla |
| 2026-06-10 | [ClinGen Batch Regression Extraction Quality Implementation Plan](2026-06-10-clingen-batch-regression-extraction-quality.md) | planned | Improve ClinGen layer-3 batch regression reliability by normalizing harmless text differences, reducing missing gene extraction, and tighten |
| 2026-06-10 | [Expose `created_at` in Evidence Fusion View](2026-06-10-expose-created-at-in-evidence-view.md) | archived | Expose the existing `created_at` timestamp from `canonical_evidence_items` through the full data pipeline — backend contracts, search index, |
| 2026-06-11 | [LinguaSeeker Pipeline Correctness Remediation Implementation Plan](2026-06-11-pipeline-correctness-remediation.md) | completed | Stop silent pipeline state corruption, evidence payload data loss, and auth/status contract drift in the production four-stage workflow. |
| 2026-06-11 | [Standalone Chat Upload AI Implementation Plan](2026-06-11-standalone-chat-upload-ai.md) | completed | Build `/chat` so users can create a chat session before any pipeline exists, keep the visible session list in browser local storage, open th |
| 2026-06-11 | [Target Anchored Evidence Extraction Implementation Plan](2026-06-11-target-anchored-evidence-extraction.md) | completed | Make ACMG evidence extraction hypothesis-driven by carrying a target gene-disease context through Phase 2 and Phase 3, rejecting context con |
| 2026-06-11 | [VS Code Settings Sync Profiles Implementation Plan](2026-06-11-vscode-settings-sync-profiles.md) | planned | Configure a lightweight, cloud-synced VS Code setup using three isolated Profiles for web/full-stack, systems programming, and AI/ML work. |
| 2026-06-12 | [Log Analysis Fixes — Implementation Plan](2026-06-12-log-analysis-fixes.md) | completed | Fix the top 13 most frequent errors and warnings found in production logs (2026-06-01 ~ 2026-06-12, ~11,000+ error/warning lines across ~450 |
| 2026-06-15 | [Chat Session Isolation Fix — Implementation Plan](2026-06-15-chat-session-isolation.md) | archived | Ensure that creating a new chat session (clicking the `+` button in the Conversations sidebar, XPath `/html/body/div[2]/div[2]/main/div/div/ |
| 2026-06-15 | [ClinGen + ClinVar Fused Benchmark Dataset Plan](2026-06-15-clingen-clinvar-fused-benchmark-dataset-plan.md) | in-progress (Phase 1+2 complete, Phase 3 | — |
| 2026-06-16 | [MinerU Local Parser: Switch to MinerU SDK API Server](2026-06-16-mineru-local-sdk-migration.md) | archived | Replace the manual PDF-to-image-to-VLM pipeline in `MinerULocalParser` with calls to a locally deployed MinerU API server (`mineru` package) |
| 2026-06-16 | [Plan A — Drop 4 Free-Text `_notes` Fields](2026-06-16-plan-a-drop-notes-fields.md) | ready | Remove the 4 catalog fields that are pure free-text and never used by any ACMG / ClinGen scoring code: `B.case_notes`, `E.computational_evid |
| 2026-06-16 | [Sparse Evidence Output Implementation Plan](2026-06-16-sparse-evidence-output-superseded.md) | archived | Reduce output tokens by ~70% by filtering out `not_found` evidence items from the extraction pipeline output, while preserving quality metri |
| 2026-06-17 | [Worktree Merge Plan](2026-06-17-worktree-merge-plan.md) | archived | Merge evaluated worktree changes into `dev` branch across 5 PRs, ordered by risk (lowest first). |
| 2026-06-18 | [Plan: Multi-Lingual Agent-Based Literature Acquisition with Early MinerU + Relevance Gate](2026-06-18-multilingual-agent-acquisition-plan.md) | archived | — |
| 2026-06-19 | [Evidence Extraction Pipeline Revision Plan](2026-06-19-evidence-extraction-pipeline-revision.md) | completed | Cut redundant LLM calls and align documentation in the 166-field evidence extraction pipeline, with surgical edits and one strict invariant: |
| 2026-06-19 | [Fused-75 F1 Dynamic Pipeline Optimization Design](2026-06-19-fused75-f1-dynamic-pipeline-optimization-design.md) | completed | — |
| 2026-06-19 | [Fused-75 F1 Dynamic Pipeline Optimization Implementation Plan](2026-06-19-fused75-f1-dynamic-pipeline-optimization-plan.md) | completed | Build a reproducible fused-75 optimization loop that maximizes source-visible F1 without tuning on the frozen test set. |
| 2026-06-19 | [Fused-75 F1 Optimization Results](2026-06-19-fused75-f1-optimization-results.md) | completed | — |
| 2026-06-20 | [P0 Entity Pipeline Fixes Implementation Plan](2026-06-20-p0-entity-pipeline-fixes.md) | archived | Fix three high-ROI gaps in the entity standardization pipeline: implement Phase 2 gene pre-normalization, expand OMIM alias import + cross-l |
| 2026-06-20 | [Target-Aware Source-Visible Extraction Design](2026-06-20-target-aware-source-visible-extraction-design.md) | completed | — |
| 2026-06-20 | [Target-Aware Source-Visible Extraction Implementation Plan](2026-06-20-target-aware-source-visible-extraction-plan.md) | completed | Add a production Phase 2 extraction variant that improves fused-75 source-visible recall and F1 by scoping catalog prompts to target-aware e |
| 2026-06-20 | [Target-Aware Source-Visible Extraction Results](2026-06-20-target-aware-source-visible-extraction-results.md) | completed | — |
| 2026-06-20 | [Variant ID Guarantee — Fix Unknown Variant IDs in Evidence DB](2026-06-20-variant-id-guarantee-plan.md) | completed | Guarantee every variant-scoped evidence record carries a resolvable, stable `variant_id` (ClinVar `external_id` preferred; deterministic int |
| 2026-06-21 | [Fused-75 Candidate-Absent Source-Visible Optimization Implementation Plan](2026-06-21-fused75-candidate-absent-source-visible-plan.md) | completed | Improve Fused-75 source-visible F1 on real data by addressing dev false negatives, especially `candidate_absent`, without tuning on the froz |
| 2026-06-21 | [Model Server Docker Decouple — Implementation Plan](2026-06-21-model-server-docker-decouple.md) | archived | Split the monolithic model-server (port 8001, 4 GPU services sharing one process) into 4 independent Docker containers — embedding, rerank,  |
| 2026-06-25 | [Lingua Seeker v1.0.0 Release Checklist](2026-06-25-v1-release-checklist.md) | in-progress | — |
| 2026-06-29 | [Chat Quick Actions Implementation Plan](2026-06-29-chat-quick-actions-design.md) | completed | Make chat welcome quick actions trigger the right product workflow instead of always sending a plain prompt. |
| 2026-06-29 | [Evidence DB Field Model Implementation Plan](2026-06-29-evidence-db-field-model-plan.md) | in-progress (Tasks 1-6 and 8-9 complete; | Improve the Evidence Database frontend field model so each route shows the fields that match its user task: find variants, judge evidence qu |
| 2026-07-01 | [Semantic Word Alignment Design](2026-07-01-semantic-word-alignment-design.md) | completed | — |
| 2026-07-01 | [Semantic Word Alignment Implementation Plan](2026-07-01-semantic-word-alignment-plan.md) | completed | Add semantic word/phrase span-pair alignment between original-language blocks and English translations, with deterministic fallback and fron |
| 2026-07-25 | [GraphRAG 集成方案](2026-07-25-graphrag-integration.md) | archived | — |
| 2026-08-01 | [dev → prod 数据库同步 Runbook](2026-08-01-dev-to-prod-sync-runbook.md) | archived | — |
| 2026-08-28 | [Archived: GIM model-panel diagnostic packet concept](2026-08-28-gim-model-panel-diagnostic-archive.md) | completed / superseded | — |
| 2026-08-31 | [Archived: ACMG 多语种案例分析方法快照](2026-08-31-acmg-case-analysis-methodology-superseded.md) | superseded historical reference | — |
| 2026-09-06 | [GIM pipeline and data correction, 2026-09-06](2026-09-06-gim-pipeline-data-iteration.md) | completed | — |
| 2026-09-21 | [npj 补充材料清理执行单](2026-09-21-npj-supplementary-cleanup-worklist.md) | completed | — |
| 2026-09-22 | [npj 原生多语言银标准验证](2026-09-22-npj-native-validation.md) | completed; working files for human revie | — |
| 2026-09-22 | npj 稿件证据审阅与修订（原文件未随本仓库提供） | completed | — |
| 2026-11-16 | [Pipeline Phase 3 切换为原文事实链](2026-11-16-source-fact-chain-pipeline-cutover.md) | completed | — |
| 2026-12-06 | [Variant-case DORA 文献筛选替换 — R1](2026-12-06-variant-case-dora-screening.md) | completed | — |
| 2026-12-12 | [Fact Chain 确定性改造执行计划](2026-12-12-fact-chain-deterministic-reform-plan.md) | implemented | —
| 2026-12-14 | [Fact Chain v2 字段对齐、中文金标覆盖增强与灰度上线记录](2026-12-14-fact-chain-v2-catalog-alignment.md) | completed | 保留 23 个 v2 字段并将 12 个新增字段对齐 Phase 4 catalog；默认切 v2，`FACT_CHAIN_FIELD_REGISTRY=v1` 可回滚。 |
| 2026-12-19 | [Agent、前端与评估仓库拆分](2026-12-19-repository-split.md) | completed | 记录三仓库边界、联调入口和本地路径迁移。 |
| 2026-12-20 | [本地三仓库布局与 Agent 入口](2026-12-20-agent-root.md) | completed | Python 入口、部署和同级联调路径。 |

## 2026-12-20 运维归档

[旧主机部署步骤](2026-06-27-backend-host-deployment-guide.md)已由当前目标提交与镜像验证流程取代。
