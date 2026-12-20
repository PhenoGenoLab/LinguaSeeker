# 本地三仓库布局与 Agent 入口

**Status:** completed
**Created:** 2026-12-20
**Completed:** 2026-12-20

本记录补充[仓库拆分记录](2026-12-19-repository-split.md)。仅涉及开发目录和调用方式。合并与发布仍需单独审查。

```text
01_ACMG_Lingua/
├── agent/       PhenoGenoLab/LinguaSeeker
├── frontend/    PhenoGenoLab/LinguaSeeker_frontend
└── eval/        PhenoGenoLab/LinguaSeeker_eval
```

父目录作为本地工作区。三个 Git 仓库互相独立，分别执行 `git -C agent status`、`git -C frontend status`、`git -C eval status`。不创建子模块。

## Agent

| 旧位置 | 当前位置 |
|---|---|
| `backend/app/main.py` | `agent/app/main.py` |
| `backend/{src,libs,tests}` | `agent/{src,libs,tests}` |
| `backend/{pyproject.toml,uv.lock,Dockerfile}` | `agent/{pyproject.toml,uv.lock,Dockerfile}` |
| 两处脚本目录 | `agent/scripts/` |
| `deploy/backend/config/` | `agent/deploy/backend/config/` |
| `database/` | `agent/database/` |

在 `agent/` 执行 `uv sync --locked` 和 `uv run uvicorn app.main:app --reload`。迁移命令使用 `uv run alembic -c database/alembic.ini heads` 查看版本。镜像以仓库根目录作为构建上下文，容器工作目录为 `/app`。离线部署首次换目录时构建完整镜像，后续才使用按文件覆盖。

配置、日志和流水线目录均从 Agent 根目录解析。图片接口仅查询 `output/cross_lingual/` 与 `data/annotation/`。开发数据库仍由外部 `06_Docker/database` 提供。

## 跨仓库运行

- 在 `frontend/` 运行 `bun install --frozen-lockfile` 和 `bun run dev`。通过本地环境中的 `BACKEND_URL` 连接 Agent。
- 在 `eval/` 运行 `./scripts/with-agent-env.sh pytest -q`。默认加载同级 `../agent/`，自定义目录通过 `LINGUASEEKER_AGENT_ROOT` 设置。
- 批处理入口优先读取 `INPUT_DIR`，其次使用 `LINGUASEEKER_EVAL_BENCHMARK_ROOT` 指定的数据根。默认取同级 `../eval/benchmark/runners/downloads/filtered`。旧检出名 `LinguaSeeker_eval` 仅在同级 `eval/` 缺失时使用。
- 各仓库使用各自的依赖环境。包含凭据的文件、受控原文和审阅记录只保存在已授权的本地目录。迁移后按原清单校验本地只读输入。
