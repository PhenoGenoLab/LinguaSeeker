# Agent 仓库边界修复

**Status:** completed
**Created:** 2026-12-20
**Completed:** 2026-12-21

本记录归档本地实现与工程验收。改动保留在隔离分支
`fix/repository-boundaries`，人工审查、合并、推送与部署均另行进行。
用户确认保留 `BAAI/bge-m3`，未切换已有向量模型。

## 修复范围

| 边界 | 行为与回归 |
|---|---|
| 个人账户 | 有效个人 Cookie 与有效代理认证头并存时，当前账户、查询与提交一致。错误认证头仍拒绝。见 `tests/api/test_auth.py`。 |
| 生产配置 | 生产环境必须有独立会话签名配置，空值、空白和与认证配置同值均拒绝。三环境模型标识与分层配置一致。见 `tests/core/test_environment_boundary.py` 和 `test_config.py`。 |
| 批处理恢复 | 状态绑定原始输入、请求、目录、目标和相关设置。独占状态锁，拒绝错属响应与无效运行 ID，忽略类型损坏的历史状态并保留字节。见 `tests/runs/test_document_batch.py`。 |
| 进程与数据 | 预览不启动服务或读取 vault。只管理本次启动的进程，端口占用时停止启动。运行状态与 PID 从当前 Git 树移除。测试使用临时目录，不清理已有产物。见 `tests/runs/test_batch_ownership.py` 与真实 uv 子进程回放 `test_batch_process_supervision.py`。 |
| 产生版本 | 新事实链保存镜像构建版本或干净本地检出的 Agent 提交，脏工作树与无法确认时留空。普通检出和 worktree 均覆盖暂存、未暂存、未跟踪及忽略状态。旧产物重写不补成当前版本。见 `tests/pipeline/test_fact_chain_service_config.py`。 |
| 发布 | 切换检出目录和搬移主机数据前检查目标布局及镜像。启动已校验的不可变摘要，健康检查通过后执行迁移。见 `tests/runs/test_deploy_boundaries.py`。 |

当前维护入口为[批处理指南](../../agents/batch-runner.md)与
[主机发布指南](../../active/2026-06-27-backend-host-deployment-guide.md)。
三仓综合验收入口保存在同级 Eval 的
`tests/verification/run_repository_boundaries.sh`，运行前须准备三仓依赖和
CI 固定的 Bun。它保存实际提交、工具版本、覆盖报告和逐项变异日志，
在新日志目录内执行，遇到失败即退出。

发布脚本在构建标记提交前必须成功取得 Git 状态。干净、已改动及损坏索引的临时仓库分别验证了正确标记、无版本本地构建和拒绝构建。最终 Compose 镜像查询即使输出了预期标签，退出失败时也不会启动容器或执行迁移。

## 验收范围与限制

全量测试采用 `tests/verification/offline/sitecustomize.py`，拒绝外发连接。
认证、最小 CI 与完整测试分别执行。部署回放使用临时 Git 仓库和 Docker 替身，
不代表真实镜像、线上权限、主机网络、模型服务或数据库迁移兼容性已经验证。
外部服务测试的跳过项仍需在相应环境执行。

历史 Git 对象中仍有旧运行状态与评估审阅记录，本轮没有改写历史。
受控 Pilot-45 快照保持原来的本地只读位置，未复制或发布。
production 的既有环境模板带公开绑定示例，实际主机环境未读取或修改，
运维人员应按发布指南明确设置获准的监听地址。

验收单由本轮自主编写，没有单独取得人工批准。
未进行独立验证。秘密检查采用模式扫描，损坏的 ggshield 未提供熵检测。
这些限制均应随改动进入人工审查。
