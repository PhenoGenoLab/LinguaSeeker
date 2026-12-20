# 旧主机部署步骤归档

**Status:** superseded
**Created:** 2026-06-27
**Archived:** 2026-12-20

当前操作依据为[Agent 主机发布指南](../../active/2026-06-27-backend-host-deployment-guide.md)。
旧说明涉及旧容器名、迁移路径与启动顺序，不再作为可执行步骤。

2026-12-20 的流程先校验目标提交、应用布局与不可变镜像摘要，
再切换检出目录、按需迁移旧主机目录、启动服务并执行数据库迁移。
此记录保留变更结论，原文在边界修复前的提交中保存。

```bash
git show df95d6f18b1060bd4bd84d4229438044858e6eab:docs/active/2026-06-27-backend-host-deployment-guide.md
```

本轮没有发布真实镜像、连接业务数据库或在部署主机执行迁移。
