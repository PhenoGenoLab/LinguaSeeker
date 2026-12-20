# deploy

> 本仓库只部署 Agent。前端由同级 `../frontend/` 仓库构建并维护静态站点。

## 目录

```
deploy/
├── backend/
│   ├── config/         # 后端分层配置（defaults / environments / vault）
│   ├── dev/            # 本地数据库（include 06_Docker/database）+ .env 守卫文件
│   ├── staging/        # 预发布后端（外部数据库）
│   └── production/     # 生产后端
└── scripts/             # Agent 镜像和离线部署脚本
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

```

等价的原生命令（`docker compose` 会自动读取 compose 文件同目录的 `.env`）：

```bash
docker compose -f deploy/backend/dev/docker-compose.yml up -d
docker compose -f deploy/backend/staging/docker-compose.yml up -d
docker compose -f deploy/backend/production/docker-compose.yml up -d
```

示例注释中的 `deploy/frontend/dev/.env.local` 相对于前端仓库。生产 Compose 注释中的 `../frontend/dist/` 指同级前端的构建产物。

前端开发代理通过 `BACKEND_URL` 选择 Agent 地址。生产反向代理转发业务 API、任务 API 与健康检查，移除站点挂载前缀。

## 离线部署（推荐，不走 Docker Hub）

上传目标从本地仓库执行，经普通 SSH 到 `SSH_HOST`（默认 `npd`），不调用远端 Docker 或 `sudo`。镜像加载、容器重建由有 Docker 权限的生产操作者另行执行。

首次切换到 Agent 根目录布局时，按[主机部署指南](../docs/active/2026-06-27-backend-host-deployment-guide.md)准备依赖归档，执行 `./deploy/scripts/build_push_backend_image.sh --no-push --tag agent-base`。后续增量构建可指定 `BASE_IMAGE=lingua-seeker-backend:local`。构建前会检查本地基础镜像的工作目录、入口和配置文件，旧版 `/app/backend` 镜像需要完整重建。

```bash
# 1) 同步 compose / 生产 YAML（默认不覆盖 .env 与 vault，密钥以服务器为准）
make deploy-config

# 2) 本地构建并上传离线镜像（可用 FILES 仅覆盖指定 src/ 源文件）
make deploy-image TAG=20261202

# 3) 或仅上传变更文件，不修改镜像或运行中的容器
make deploy-hotfix FILES="src/dao/postgresql/graph_repository.py"

# 4) 由生产操作者载入并启用镜像后，验收现网
make deploy-verify
```

镜像归档位于远端 `images/lingua-backend-<TAG>.tar.gz`，包含指定 `TAG`，不移动 `latest`；散文件位于 `images/hotfix/`。上传完成不代表已上线。

可选环境变量：`SSH_HOST`、`DEPLOY_ROOT`、`IMAGE`、`TAG`、`BASE_IMAGE`、`FORCE_ENV=1`（强制上传 `.env`，会覆盖服务器凭据）、`DRY_RUN=1`（只打印命令）。

## 配置与密钥

| 环境 | compose | 配置 / 密钥 |
|------|---------|------------|
| dev | `deploy/backend/dev/docker-compose.yml`（include 到 `06_Docker/database`） | `deploy/backend/config/environments/development.yaml` + `deploy/backend/config/vault/development.yaml`；数据库凭据在 `06_Docker/database/.env`（`deploy/backend/dev/.env` 保留供脚本检查存在性） |
| staging | `deploy/backend/staging/docker-compose.yml` | `deploy/backend/config/environments/staging.yaml` + `deploy/backend/config/vault/staging.yaml`；`deploy/backend/staging/.env` |
| production | `deploy/backend/production/docker-compose.yml` | `deploy/backend/config/environments/production.yaml` + `deploy/backend/config/vault/production.yaml`；`deploy/backend/production/.env` |

- 后端分层配置在 `deploy/backend/config/`；前端 Vite 环境模板在同级 `../frontend/deploy/frontend/{dev,staging,production}/env.example`。
- compose 只读挂载 `deploy/backend/config/...` 到容器内 `/app/deploy/backend/config/...`，不再保留副本。
- 本仓库忽略 `.env` 和 `deploy/backend/config/vault/*.yaml`。前端的 `.env.local` 由前端仓库单独忽略。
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
 nginx / 静态托管  ── /            → ../frontend/dist（SPA）
    |
    +── /api/v1, /api/v2, /health ─→ Backend (FastAPI :8000)
                                          |
                                          +→ PostgreSQL :5432（含图存储 graph_nodes/graph_edges）
                                          +→ Redis :6379
                                          +→ 外部推理服务（独立项目）
```

## 系统要求

- Docker CE 20.10+ / Docker Compose v2
- 后端镜像由 `deploy/scripts/build_push_backend_image.sh` 在本地构建推送

详见 [后端主机部署指南](../docs/active/2026-06-27-backend-host-deployment-guide.md)。
