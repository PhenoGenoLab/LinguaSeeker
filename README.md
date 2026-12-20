# LinguaSeeker

> 医学遗传学文献自动化和结构化证据提取的多智能体基础设施平台。提供证据管线：文献获取与数字化、原文事实链（分窗→抽取→核验→事实英译→双语展示）、实体标准化与知识对齐、双语可视化与专家反馈。

## 仓库边界

`01_ACMG_Lingua/` 是本地工作区，三个子目录各有独立的 Git 历史、依赖和测试。请在对应目录执行 Git 命令。三个仓库之间没有子模块。

| 本地目录 | GitHub 仓库 | 入口 |
|---|---|---|
| `agent/` | `PhenoGenoLab/LinguaSeeker` | `app/main.py` 提供 `/api/v1/`、`/api/v2/` 和 `/health` |
| `frontend/` | `PhenoGenoLab/LinguaSeeker_frontend` | 在仓库根目录执行 `bun run dev`，通过 `BACKEND_URL` 指向 Agent |
| `eval/` | `PhenoGenoLab/LinguaSeeker_eval`（需授权） | 独立运行评估，联调通过 `scripts/with-agent-env.sh` 加载 Agent |

已在 `01_ACMG_Lingua/agent/` 检出本仓库时，可从 `01_ACMG_Lingua/` 按需检出另外两个仓库。

```bash
git clone --branch dev git@github.com:PhenoGenoLab/LinguaSeeker_frontend.git frontend
git clone --branch dev git@github.com:PhenoGenoLab/LinguaSeeker_eval.git eval
```

Agent 本身可独立启动和测试。若使用其他检出目录，在 Eval 环境设置 `LINGUASEEKER_AGENT_ROOT` 指向 Agent 仓库根目录。详见[目录迁移说明](docs/archive/plans/2026-12-20-agent-root.md)。

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端 | Python 3.12、FastAPI、SQLAlchemy 2.0（async）、Alembic、LangGraph、AgentScope |
| 原生 I/O | Rust 扩展 `rust-io`（PyPI wheel，含 `rust_io.net` / `rust_io.files`） |
| 推理 | 外部 Docker 容器：Embedding(:8002)、Rerank(:8003)；文档解析使用远程 MinerU API |
| 存储 | PostgreSQL 18（pgvector + 知识图谱表）、Redis 8.0 |
| 基础设施 | Docker Compose、GitHub Actions |

## 项目结构

```
.
├── app/                        # 入口点（main.py）
├── src/                        # 业务逻辑（编排垂直切片架构）
│   ├── pipeline/
│   │   ├── graph/              #   LangGraph 拓扑 + 阶段适配器（拓扑、acquisition、parsing、fact_chain、standardization、lifecycle）
│   │   └── skills/             #   垂直 agent 包：acquisition、parsing、extraction、translation、review、standardization、graph_retrieval、runtime
│   ├── runs/                   # 一次 run 的生命周期（runner、dispatcher、状态持久化）
│   ├── api/                    # FastAPI 路由：v1（业务）、v2（目录 run / 批处理 agent job）
│   ├── core/                   # 配置 + 基础层（foundation、shared 契约与确定性工具、tools、adapters）
│   ├── ports/                  # 外部服务端口定义
│   ├── dao/                    # 数据访问（PostgreSQL、Redis）
│   └── utils/                  # 共享工具
├── libs/                       # 本地库（config-loader、lit-acquisition 源码）
├── tests/                      # 后端测试
├── pyproject.toml              # Python 项目（uv 管理，uv.lock 锁定）
├── database/                       # Alembic 迁移 + 术语数据
│   ├── migrations/versions/        # SQL 迁移脚本
│   ├── seeds/                      # 种子数据
│   └── terminology_database/       # 参考数据（ClinVar、ClinGen、HPO 等）
├── deploy/                         # 后端容器与环境配置
│   └── backend/
│       ├── config/                 # 后端分层配置（defaults/environments/vault）
│       ├── dev/                    # 本地数据库（include 06_Docker/database）
│       ├── staging/                # 预发布后端
│       └── production/             # 生产后端
├── docs/                           # 文档（active、planned、archive、diagrams）
├── scripts/                        # 项目级运维脚本（dev、回填、同步）
├── data/                           # 测试 PDF + 管线运行产物
├── artifacts/                      # 数据库导出和术语导出
├── AGENTS.md                       # 项目规则和约定
└── README.md
```

## 快速开始

### 前置条件

- Docker & Docker Compose
- [uv](https://docs.astral.sh/uv/)（Python 包管理器）

> `rust-io` 以 PyPI wheel 形式安装，无需本地 Rust 工具链。

### 本地开发

```bash
# 在 agent/ 仓库根目录运行
# 1) 启动开发基础设施（Postgres 18 + Redis 8）
./scripts/dev/start_backend_dev.sh --infra up -d

# 2) 后端（:8000）
uv sync --locked
uv run uvicorn app.main:app --reload

# 或从仓库根目录一步启动基础设施和后端
./scripts/dev/start_backend_dev.sh --with-infra
```

| 服务 | 地址 |
|------|------|
| 后端 API | `http://localhost:8000` |
| PostgreSQL | `localhost:5432` |
| Redis | `localhost:6379` |

**推理服务（外部）：**

模型推理（Embedding、Rerank）由外部 Docker 容器提供，在 `deploy/backend/config/` 中配置服务 URL。

## 开发命令

| 命令 | 描述 |
|------|------|
| `uv run ruff check` | 后端代码检查 |
| `uv run pytest` | 运行所有后端测试 |
| `uv run python -c "import rust_io.net, rust_io.files"` | 检查 Rust 扩展可用 |

CI（`.github/workflows/ci.yml`）执行后端 Ruff + Mypy + 确定性单测。

## 部署

### 数据库环境

| 环境 | 数据库 | Schema | 用户 |
|------|--------|--------|------|
| Development | `dev_lingua_seeker` | `lingua_seeker` | `lingua_seeker` |
| Staging | `staging_lingua_seeker` | `lingua_seeker` | `lingua_seeker` |
| Production | `lingua_seeker` | `lingua_seeker` | `lingua_seeker` |

### 后端容器

FastAPI 容器使用外部 PostgreSQL 和 Redis。前端仓库负责静态构建与反向代理配置。

```bash
make dev-up          # 本地 Postgres/Redis
make dev-backend     # 本机启动 FastAPI（热重载）

make staging-up      # 预发布后端
make prod-up         # 生产后端

```

统一入口见根目录 `Makefile`，部署细节见 [deploy/README.md](deploy/README.md)，后端主机步骤见 [部署指南](docs/active/2026-06-27-backend-host-deployment-guide.md)。

## 分支策略

- **`dev`** — 主开发分支
- **`master`** — 仅手动合并，禁止直接推送

## 约定

详见 [AGENTS.md](./AGENTS.md)。关键要点：

- 包管理器：`uv`（Python）；Rust 扩展以 PyPI wheel 形式引入，无需本地工具链
- 日志：`loguru`，输出到 `logs/`
- 测试：`pytest`（后端）
- 代码风格：Google Style Guide，Ruff（Python）和 ESLint（TypeScript）
- 提交信息：Conventional Commits（`feat:`、`fix:`、`docs:` 等）
- API 版本：`/api/v1/` 承载业务 API，`/api/v2/` 承载目录 run 与批处理 agent job；破坏性变更升级版本号
