# deploy

> 后端容器 + 前端静态构建。前端不打镜像：`bun run build` 产出 `frontend/dist/`，由静态服务器 / nginx 托管并把 `/api/v1` 反代到后端。

## 目录

```
deploy/
├── backend/
│   ├── config/         # 后端分层配置（defaults / environments / vault）
│   ├── dev/            # 本地数据库（include 06_Docker/database）+ .env 守卫文件
│   ├── staging/        # 预发布后端（外部数据库）
│   └── production/     # 生产后端
└── frontend/
    ├── dev/            # Vite env（dev，含 API_KEY）
    └── production/     # Vite env（生产静态构建）
```

## 快速开始

统一入口在仓库根目录的 `Makefile`：

```bash
make help            # 列出所有目标

make dev-up          # 启动本地数据库容器
make dev-backend     # 本机启动 FastAPI（热重载）
make dev-down        # 停止数据库容器（保留数据卷）

make staging-up      # 部署预发布后端
make staging-logs    # 跟踪预发布日志

make prod-up         # 部署生产后端
make prod-status     # 查看生产容器状态

make frontend-build  # 构建 frontend/dist（开发环境）
make frontend-deploy # 构建并上传 dist（生产，deploy/scripts/deploy_frontend.sh）
```

等价的原生命令（`docker compose` 会自动读取 compose 文件同目录的 `.env`）：

```bash
docker compose -f deploy/backend/dev/docker-compose.yml up -d
docker compose -f deploy/backend/staging/docker-compose.yml up -d
docker compose -f deploy/backend/production/docker-compose.yml up -d
```

前端构建按 Vite mode 选择 env 目录：`development` → `deploy/frontend/dev`，`production`/`staging` → `deploy/frontend/production`。

## 离线部署（推荐，不走 Docker Hub）

本地与云端都优先 `docker compose`（v2）；云端无 v2 插件时脚本自动回退 `docker-compose`（v1）。
所有目标从本地仓库执行，经 SSH 到 `SSH_HOST`（默认 `npd`），远程步骤会 `sudo` 提示密码。

```bash
# 1) 同步 compose / 生产 YAML（默认不覆盖 .env 与 vault，密钥以服务器为准）
make deploy-config

# 2) 全量离线镜像：本地 delta 构建 → gzip → rsync → docker load → tag latest
make deploy-image TAG=20261202

# 3) 或增量热修：只传变更文件并 commit 进镜像，秒级完成
make deploy-hotfix FILES="backend/src/dao/postgresql/graph_repository.py"

# 4) 启动 / 重启并等待 /health
make deploy-restart

# 5) 重建图数据（术语 seed 前台 + 文献 backfill 后台）
make deploy-graph

# 6) 验收（本地 health、公网 health、MECP2 图接口）
make deploy-verify
```

可选环境变量：`SSH_HOST`、`DEPLOY_ROOT`、`IMAGE`、`TAG`、`BASE_IMAGE`、`FORCE_ENV=1`（强制上传 `.env`，会覆盖服务器凭据）、`DRY_RUN=1`（只打印命令）。

## 配置与密钥

| 环境 | compose | 配置 / 密钥 |
|------|---------|------------|
| dev | `deploy/backend/dev/docker-compose.yml`（include 到 `06_Docker/database`） | `deploy/backend/config/environments/development.yaml` + `deploy/backend/config/vault/development.yaml`；数据库凭据在 `06_Docker/database/.env`（`deploy/backend/dev/.env` 保留供脚本检查存在性） |
| staging | `deploy/backend/staging/docker-compose.yml` | `deploy/backend/config/environments/staging.yaml` + `deploy/backend/config/vault/staging.yaml`；`deploy/backend/staging/.env` |
| production | `deploy/backend/production/docker-compose.yml` | `deploy/backend/config/environments/production.yaml` + `deploy/backend/config/vault/production.yaml`；`deploy/backend/production/.env` |

- 后端分层配置在 `deploy/backend/config/`；前端 Vite env 在 `deploy/frontend/{dev,production}/`。
- compose 只读挂载 `deploy/backend/config/...` 到容器内 `/app/deploy/backend/config/...`，不再保留副本。
- `.env`、`deploy/backend/config/vault/*.yaml`、`deploy/frontend/*/.env.local` 均在 `.gitignore` 中，按对应 `.example` 创建。
- 数据库凭据以 `06_Docker/database/.env` 为准，必须与 `deploy/backend/config/vault/development.yaml` 一致；该 stack 用 external 卷引用旧的 `dev-infra_*` 数据卷，数据不迁移。

## 从旧布局迁移

compose 项目名：staging = `staging`、production = `backend-host`；dev 数据库容器由 `06_Docker/database` 管理（项目名 `database`，卷名仍是 `dev-infra_*`）。旧目录中的 host 侧文件需要一次性搬移：

```bash
# 生产主机：旧 deploy/compose/backend-host 或上一版 deploy/production
mv <旧目录>/.env deploy/backend/production/.env
mv <旧目录>/{data,logs,downloads,output} deploy/backend/production/
mv deploy/backend/production/config/vault/production.yaml \
   deploy/backend/config/vault/production.yaml

# 预发布主机
mv <旧目录>/.env deploy/backend/staging/.env        # 如存在
```

CI 的 `deploy` workflow 在 production 上会自动完成 `.env`、数据目录与 vault 的迁移（幂等）。预发布若此前用旧 `backend-host` compose 运行过，切换后新栈属于 `staging` 项目，请确认旧容器后再清理：

```bash
docker compose -p backend-host down    # 仅在预发布主机执行
```

## 拓扑

```
Internet
    |
    v
 nginx / 静态托管  ── /            → frontend/dist（SPA）
    |
    +── /api/v1, /health ──────────→ Backend (FastAPI :8000)
                                          |
                                          +→ PostgreSQL :5432（含图存储 graph_nodes/graph_edges）
                                          +→ Redis :6379
                                          +→ 外部推理服务（独立项目）
```

## 系统要求

- Docker CE 20.10+ / Docker Compose v2
- 后端镜像由 `deploy/scripts/build_push_backend_image.sh` 在本地构建推送

详见 [后端主机部署指南](../docs/active/2026-06-27-backend-host-deployment-guide.md)。
