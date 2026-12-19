# Agent、前端与评估仓库拆分

**Status:** completed
**Created:** 2026-12-19
**Completed:** 2026-12-19

本记录覆盖代码拆分。Agent 的合并与发布仍需人工审查。前端和评估仓库各自从快照建立 `dev`，不继承 Agent 的 Git 历史。三者互为同级目录，无子模块。

| 位置 | 运行方式 |
|---|---|
| Agent | 继续使用原地址。在本仓库运行后端、数据库脚本和后端配置检查 |
| `LinguaSeeker_frontend` | 在该仓库根目录执行 `bun install --frozen-lockfile` 和 `bun run dev`，通过 `BACKEND_URL` 选择 Agent |
| `LinguaSeeker_eval` | 在该仓库执行 `uv sync --locked` 和 `uv run --locked pytest -q`。通过 `./scripts/with-agent-env.sh` 加载 Agent 适配器 |

## 本地迁移

- 已有的前端环境文件留在本地。核对新仓库 `deploy/frontend/` 的各环境模板后，在对应目录的 `.env.local` 配置必要的覆盖值。
- 批量处理脚本按 `INPUT_DIR`、`LINGUASEEKER_EVAL_BENCHMARK_ROOT`、同级 Eval 默认数据目录的顺序定位筛选结果。跨仓库使用绝对路径，执行前核实输入授权。
- 图片接口保留既有 HTTP 路径，从 Agent 的 `backend/output/cross_lingual/` 和 `data/annotation/` 查找 `<文档>/images/<文件名>`。原 `benchmark/annotation/` 中需对用户展示的图片，应逐项核对权限后迁至 `data/annotation/`，保留文档目录层级。不要链接或挂载评估输入。
- 评估数据与运行输出由本地评估工作区管理。切换分支不会迁移忽略文件。正式发布前对比各仓库的版本、API 路径与代理配置，单独复核 Agent 待发布的提交范围。
