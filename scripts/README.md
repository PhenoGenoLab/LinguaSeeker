# Scripts

> 项目级脚本已按所属范围拆分到对应模块，本目录只保留跨模块的开发/管线/分析工具。

## 位置索引

| 范围 | 位置 | 内容 |
|------|------|------|
| 部署 | `deploy/scripts/` | 后端镜像构建推送、前端 dist 部署 |
| 数据迁移/同步 | `database/migration/` | `sync_dev_to_prod.sh`、`sync_neo4j.sh`、backfill、seed、索引、读模型、业务表重置 |
| 数据导入/清理/导出 | `database/scripts/{import,cleanup,export}/` | 术语/基准导入、未映射实体清理、业务数据导出 |
| 基准测试 | `benchmark/scripts/` | 分片运行、B8 评估、ground-truth PDF 生成、数据集转换 |
| CI | `.github/scripts/` | `check_hardcoded_secrets.sh`（secret-scan workflow 调用） |
| 开发服务器 | `scripts/dev/` | `start_backend_dev.sh`、`start_frontend_dev.sh` |
| 管线批处理 | `scripts/pipeline/` | `run_document_batch.py`、`run_filtered_batch.sh` |
| 日志分析 | `scripts/analysis/` | `analyze_logs.py` |

## 常用入口

```bash
# 部署（统一走 Makefile）
make help
make dev-up / dev-backend / dev-down
make staging-up / prod-up
make frontend-build / frontend-deploy

# 数据迁移
bash database/migration/sync_neo4j.sh --dry-run
bash database/migration/sync_dev_to_prod.sh --help

# 数据导入
uv run python database/scripts/import/import_terminology.py --help

# 管线批处理
uv run python scripts/pipeline/run_document_batch.py --help
```

## 说明

- Python 脚本通过 `uv` 使用 backend 虚拟环境；shell 脚本自行解析仓库根目录。
- 迁移脚本从 `deploy/backend/config/` + `ENVIRONMENT` 读取目标环境。
- `benchmark/scripts/run_*.sh` 仍含本机绝对路径，迁移到其他机器前需自行调整。
- 原先的 `scripts/archive/` 一次性脚本已删除，可从 git 历史找回。
