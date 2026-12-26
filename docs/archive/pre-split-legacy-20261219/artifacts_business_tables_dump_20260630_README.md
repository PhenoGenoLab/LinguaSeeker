# Business Tables Dump — 2026-06-30

> 来源：`dev_lingua_seeker` 数据库（PostgreSQL 18 + pgvector）
> Schema：`lingua_seeker`
> Alembic head：`pipeline_jobs_20260625`
> 格式：PostgreSQL 自定义格式（`-Fc`，pg_restore 兼容）
> 大小：47 MB

## 概述

2026-06-30 的业务表数据导出（18 张表），包含 `lingua_seeker` schema 中除 `terminology_*` 和 `alembic_*` 外的所有业务表。相比上一版本新增了 `pipeline_jobs`、`document_annotations`、`document_processing_cache` 等表。

## 包含表（18）

| 表名 | 用途 |
|------|------|
| `source_documents` | 源文献文档 |
| `source_document_identifiers` | 每文档外部 ID |
| `document_annotations` | 段落级双语注释 |
| `document_processing_cache` | L2 管线结果缓存（JSONB） |
| `processing_runs` | 管线运行元数据 |
| `pipeline_run_states` | 每运行状态机行 |
| `pipeline_jobs` | 管线任务队列 |
| `run_evidence_items` | 每运行提取的证据 |
| `canonical_evidence_items` | 去重规范证据 |
| `evidence_entity_bindings` | 证据 ↔ 实体链接 |
| `normalized_entities` | 标准化实体 |
| `entity_merge_events` | 实体合并审计日志 |
| `literature_profiles` | CQRS 读模型配置 |
| `frontend_search_index` | 前端搜索索引 |
| `chat_sessions` | 专家聊天会话 |
| `chat_messages` | 聊天消息（含 action JSONB） |
| `review_audit_events` | 专家审查审计跟踪 |
| `users` | 应用用户 |

## 恢复

```bash
pg_restore -h 127.0.0.1 -p 5432 -U lingua_seeker -d dev_lingua_seeker \
  --schema=lingua_seeker \
  --clean --if-exists \
  artifacts/business_tables_dump_20260630/dev_lingua_seeker_business_tables.dump
```

干净目标数据库需先应用 Alembic 迁移再恢复：

```bash
uv run alembic -c database/alembic.ini upgrade head
pg_restore -h 127.0.0.1 -p 5432 -U lingua_seeker -d dev_lingua_seeker \
  --schema=lingua_seeker --data-only \
  artifacts/business_tables_dump_20260630/dev_lingua_seeker_business_tables.dump
```

## 排除项

- `terminology_*`（4 张表，~12.7 GB）— 单独导出为 CSV.gz（见 `../terminology_export_20260629/`），或通过 `scripts/data/import/import_terminology.py` 重新导入
- `alembic_version` — 由 Alembic 迁移管理

## 验证

```bash
# 列出归档内容
pg_restore -l artifacts/business_tables_dump_20260630/dev_lingua_seeker_business_tables.dump
```
