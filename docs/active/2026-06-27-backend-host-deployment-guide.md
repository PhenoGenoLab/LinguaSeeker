# Agent 主机发布指南

**Status:** reference
**Created:** 2026-06-27
**Updated:** 2026-12-20

三个仓库独立。Agent Compose 只启动应用，PostgreSQL、Redis、模型服务和
前端站点有各自的运行环境。当前应用布局为仓库根目录的 `app/`、`src/`
及 `database/`。旧部署说明已[归档](../archive/plans/2026-06-27-backend-host-deployment-guide.md)。

## 准备与配置

发布操作应在已审查的提交上进行。先备份运行目录与数据库，并核对实际镜像、
环境和主机。构建机器需要已锁定的依赖和 `docker-artifacts/` 中的运行时归档。
服务器需要能执行本文命令的 Bash、Git 和 Docker Compose。

| 环境 | 工作流目标分支 | 主机配置 | 本地产物 |
|---|---|---|---|
| production | master | `deploy/backend/production/.env` 与 `config/vault/production.yaml` | Compose 目录下的 data、logs、downloads、output |
| staging | dev | `deploy/backend/staging/.env` 与 `config/vault/staging.yaml` | backend_data 等命名卷 |

表中的 vault 路径相对于 `deploy/backend/`。应用层读取
`defaults/main.yaml`、`environments/<env>.yaml`、只读挂载的
`vault/<env>.yaml`，进程环境覆盖文件。真实凭据只留主机，不入 Git 或镜像。

两个 Compose 环境均可从运行环境或主机 vault 获得独立的认证与会话签名配置。
production 拒绝空白或相同的两个值，禁止依赖开发回退。
若环境变量显式设为空，应用会按显式空值处理并拒绝启动，
应移除覆盖并修正主机配置。数据库密码仍需按 Compose 的必填项提供。

Compose 默认回环监听。现有 `.env.example` 带有公开绑定示例，
复制模板后明确设置 `BACKEND_BIND=127.0.0.1` 或获准的内网地址。
本轮未修改任何实际主机环境文件。只读配置须能被容器 UID 1000 读取，
运行目录或命名卷须能被该 UID 写入。模型标识继续使用 `BAAI/bge-m3`
和 `BAAI/bge-reranker-v2-m3`。

## 构建与版本

`deploy/scripts/build_push_backend_image.sh` 从仓库根 Dockerfile 构建，
先检查运行时归档，再检查镜像布局。发布镜像必须来自已提交的干净工作区。
脚本写入 OCI revision 标签和容器中的 `AGENT_REVISION`。
`--no-push` 可用于本地构建检查，脏工作区的本地镜像不会声明提交版本。

```bash
./deploy/scripts/build_push_backend_image.sh --tag reviewed-release --no-push
```

去掉 `--no-push` 会向配置的镜像仓库发布，需要相应授权。
运行时归档另有自己的来源，提交标签不能替代依赖归档审查。
离线增量镜像混合多个版本，`offline_deploy.sh` 会清空继承的产生版本。
它不能作为本流程中声明完整目标提交的候选镜像。

## 发布顺序

GitHub 手动工作流 production 读取 master，staging 读取 dev。
工作流从 fetch 得到的提交读取 `deploy_agent.sh`，按以下顺序执行。

1. 核对提交格式、应用布局、迁移配置、Compose 与环境 YAML。
2. 拒绝已跟踪文件的未提交修改，查找主机环境文件与 vault。
3. 用目标 Compose 解析实际镜像，拉取后取不可变摘要。
4. 对该摘要检查 OCI 标签、容器版本、入口、迁移文件与凭据排除。
5. 切换到该提交，再按需迁移旧 production 配置和目录。
6. 按已检查的摘要启动，等待健康检查，再在运行容器执行 Alembic。
7. 保留原镜像供排查，本流程不清理镜像。

旧 master 缺少当前发布脚本时，工作流会在切换或搬移之前退出。
必须先按人工合并流程部署新布局。本说明不代表 master 已更新。
直接在主机执行以下入口会实施实际发布，需同等授权。

```bash
bash deploy/scripts/deploy_agent.sh "$REVIEWED_COMMIT" staging "$REVIEWED_IMAGE_TAG"
```

旧 production 目录为 `deploy/compose/backend-host` 或 `deploy/production`。
只在新位置不存在时搬移文件，不合并数据目录。重复执行保留新位置。
staging 使用命名卷，不能把 production 目录迁移方式直接应用到它。
自动流程不会处理数据库回滚或应用不兼容的降级，失败后按备份与日志处置。

## 离线验证与排查

```bash
uv run --locked pytest -q tests/runs/test_deploy_boundaries.py tests/core/test_environment_boundary.py
```

主机演练用临时 Git 仓库和 Docker 替身，覆盖两环境、
缺文件、脏工作区、版本不符、摘要缺失和启动失败。
它不会拉取真实业务镜像或启动业务服务。

镜像不符时检查目标提交、构建标签和依赖归档，禁止通过重贴版本标签跳过校验。
启动失败时先看 Compose 健康检查与应用日志。数据库迁移仅在等待成功后开始。
本地测试无法证明线上挂载权限、网络、推理资源或数据库迁移兼容性。
