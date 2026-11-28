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
                                          +→ PostgreSQL :5432
                                          +→ Redis :6379
                                          +→ Neo4j :7687
                                          +→ 外部推理服务（独立项目）
```

## 系统要求

- Docker CE 20.10+ / Docker Compose v2
- 后端镜像由 `deploy/scripts/build_push_backend_image.sh` 在本地构建推送

详见 [后端主机部署指南](../docs/active/2026-06-27-backend-host-deployment-guide.md)。
