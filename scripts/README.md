# Scripts

> 项目级脚本已按所属范围拆分到对应模块，本目录包含跨模块的开发、管线和分析工具，以及[阶段运行与术语脚本](../docs/agents/scripts.md)。

## 位置索引

| 范围 | 位置 | 内容 |
|------|------|------|
| 部署 | `deploy/scripts/` | 后端镜像构建推送 |
| 数据迁移/同步 | `database/migration/` | `sync_dev_to_prod.sh`、graph seed/backfill、读模型、业务表重置 |
| 数据导入/清理/导出 | `database/scripts/{import,cleanup,export}/` | 术语导入、未映射实体清理、业务数据导出 |
| CI | `.github/scripts/` | `check_hardcoded_secrets.sh`（secret-scan workflow 调用） |
| 开发服务器 | `scripts/dev/` | `start_backend_dev.sh` |
| 管线批处理 | `scripts/pipeline/` | `run_document_batch.py`、`run_filtered_batch.sh` |
| 日志分析 | `scripts/analysis/` | `analyze_logs.py` |

## 常用入口

```bash
# 部署（统一走 Makefile）
make help
make dev-up / dev-backend / dev-down
make staging-up / prod-up

# 数据迁移
bash database/migration/sync_dev_to_prod.sh --help

# 数据导入
uv run python database/scripts/import/import_terminology.py --help

# 管线批处理
uv run python scripts/pipeline/run_document_batch.py --help
```

## 说明

- Python 脚本通过 `uv` 使用 Agent 仓库根目录的虚拟环境；shell 脚本自行解析仓库根目录。
- 迁移脚本从 `deploy/backend/config/` + `ENVIRONMENT` 读取目标环境。
- `run_filtered_batch.sh` 优先使用 `INPUT_DIR`。默认读取同级 `../eval/benchmark/runners/downloads/filtered`。自定义评估数据根时将 `LINGUASEEKER_EVAL_BENCHMARK_ROOT` 设为绝对路径。分片和评估数据库命令在 Eval 内执行。
- 原先的 `scripts/archive/` 一次性脚本已删除，可从 git 历史找回。
