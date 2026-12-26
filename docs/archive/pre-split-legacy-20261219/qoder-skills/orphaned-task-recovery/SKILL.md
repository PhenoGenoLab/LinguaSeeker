---
name: orphaned-task-recovery
description: 诊断和修复服务器重启导致的孤儿后台任务问题（DB 状态卡住、前端轮询永不终止）
source: auto-skill
extracted_at: '2026-06-08T04:07:32.126Z'
---

# 孤儿后台任务恢复

## 症状

- 前端状态卡片/轮询永不更新（卡在某个中间状态）
- 后端日志只有 HTTP 请求，无业务逻辑执行记录
- DB 中任务状态为 `RUNNING`/`PENDING` 但无实际执行

## 根因

服务器重启杀死了 `asyncio.Task`，但 DB 状态未更新，前端轮询到的永远是非终态。

## 三层防御策略

### 1. 启动恢复（lifespan 阶段）

在 `app/main.py` 的 `lifespan` 中添加（注意：不要在 caller 重复 log，callee 已有 WARNING 级别日志）：

```python
# Recover pipeline runs interrupted by server restart
from src.api.v1.pipeline import get_pipeline_runner
try:
    runner = get_pipeline_runner()
    await runner.recover_orphaned_runs()
except Exception as exc:
    logger.warning("Orphaned run recovery failed: {}", exc)
```

`recover_orphaned_runs()` 仅加载非终态的 run（WHERE 过滤，非全表扫描），标记为 `FAILED`：

```python
def _derive_error_phase(state: PipelineGraphState) -> int:
    """Derive which phase was running when interrupted."""
    for phase_num in (3, 2, 1):
        detail = getattr(state, f"phase_{phase_num}_status", None)
        if detail is not None and detail.status == PhaseStatus.RUNNING:
            return phase_num
    return 0

async def recover_orphaned_runs(self) -> int:
    """Mark pipeline runs stuck in non-terminal states as FAILED after server restart."""
    async with self._session_factory() as session:
        # Only load non-terminal runs — DB-side filter avoids full table scan
        result = await session.execute(
            select(PipelineRunState).where(
                PipelineRunState.state_json["pipeline_status"].astext.in_(
                    ("pending", "running")
                )
            )
        )
        records = result.scalars().all()
        count = 0
        for record in records:
            state = PipelineGraphState.model_validate(record.state_json)
            state.pipeline_status = PipelineStatus.FAILED
            state.error_message = "Pipeline interrupted by server restart"
            state.error_phase = _derive_error_phase(state)
            state.completed_at = datetime.now(timezone.utc).isoformat()
            record.state_json = state.model_dump(mode="json")
            count += 1
        if count:
            await session.commit()
            logger.warning("Recovered {} orphaned pipeline run(s) from server restart", count)
        return count
```

**关键设计决策**：
- **WHERE 过滤**：用 JSONB 表达式 `state_json["pipeline_status"].astext` 在 DB 层过滤，避免全表扫描。需配合 `pipeline_run_states` 表的 JSONB 表达式索引。
- **error_phase 推导**：从 `phase_N_status` 字段推导实际中断的 phase，而非硬编码 0。
- **timezone-aware**：使用 `datetime.now(timezone.utc)` 避免与 DB 中 timezone-aware 列比较时出错。
- **DirectStatePersistence stub**：测试用实现添加 `recover_orphaned_runs` 方法（raise NotImplementedError），保持 Liskov 替换原则。

### 2. 运行时守卫（status endpoint）

`runner.get_last_state()` 从 DB 加载时，若状态为活跃但无对应 task，立即标记 `FAILED`：

```python
async def get_last_state(self, processing_run_id: str) -> PipelineGraphState | None:
    cached = self._last_states.get(processing_run_id)
    if cached is not None:
        return cached

    state = await self._persistence.load(processing_run_id)
    if state is None:
        return None

    # Runtime guard: DB says active but no task exists → orphaned run
    if state.pipeline_status in self._ACTIVE_STATUSES and not self.is_running(processing_run_id):
        logger.warning("Orphaned run detected on status poll: run={}", processing_run_id)
        state.pipeline_status = PipelineStatus.FAILED
        state.error_message = "Pipeline interrupted by server restart"
        state.error_phase = _derive_error_phase(state)
        state.completed_at = datetime.now(timezone.utc).isoformat()
        self.remember_state(processing_run_id, state)
        try:
            await self._persistence.save(state)
        except Exception:
            logger.exception("Failed to persist orphaned run state")
        return state

    return state
```

**Runner 错误处理中的 None 守卫**：orchestrator 崩溃前可能未设置 `error_phase`（Pydantic 默认 `None`），消费方必须处理：

```python
# In runner.start() exception handler:
last_state = self._last_states.get(run_id)
if last_state is not None:
    current_phase = (
        last_state.error_phase
        if last_state.error_phase is not None
        else _derive_error_phase(last_state)
    )
else:
    current_phase = 0
```

### 3. 前端轮询安全网

#### ChatView 手动轮询

```typescript
const pollPipelineStatus = useCallback(async (runId: string) => {
  const TERMINAL = new Set(["completed", "failed", "awaiting_review", "cancelled"]);
  const MAX_POLL_MS = 30 * 60 * 1000; // 30 min safety cap
  const startedAt = Date.now();
  let consecutiveErrors = 0;

  const poll = async () => {
    try {
      const { data } = await apiClient.get(`/pipeline/runs/${runId}/status`);
      consecutiveErrors = 0;
      setPipelineStatus({ runId, status: data.pipeline_status, phases: data.phases });
      if (!TERMINAL.has(data.pipeline_status) && Date.now() - startedAt < MAX_POLL_MS) {
        setTimeout(poll, 2000);
      }
    } catch {
      consecutiveErrors++;
      if (consecutiveErrors < 10 && Date.now() - startedAt < MAX_POLL_MS) {
        setTimeout(poll, 2000);
      }
    }
  };
  setTimeout(poll, 1000);
}, []);
```

#### usePipelineStatus React Query hook

```typescript
const TERMINAL_STATUSES = new Set(["completed", "failed", "cancelled", "awaiting_review"]);
const MAX_POLL_MS = 30 * 60 * 1000;

export function usePipelineStatus(runId: string) {
  const [startedAt] = useState(() => Date.now());
  return useQuery({
    queryKey: ["pipeline", "status", runId],
    queryFn: () => getPipelineStatus(runId),
    refetchInterval: (query) => {
      const status = query.state.data?.pipeline_status;
      if (TERMINAL_STATUSES.has(status ?? "") || Date.now() - startedAt > MAX_POLL_MS) {
        return false;
      }
      return 2000;
    },
  });
}
```

**注意**：React 编译器要求 hook 纯函数，用 `useState(() => Date.now())` 代替 `useRef(Date.now())`。

## 测试覆盖

- `test_get_last_state_marks_orphaned_run_as_failed` — DB 返回 RUNNING 但无 task → 标记 FAILED，且 `persistence.save` 被调用
- `test_get_last_state_does_not_mark_active_run_as_failed` — 有活跃 task 时不标记
- `test_recover_orphaned_runs` — 启动恢复委托测试
- `test_cancelled_task_persists_failed_state` — 取消的 task 记录 FAILED 状态，且断言 `persistence.save` 被调用（不只检查缓存）
- `test_cancelled_task_preserves_current_phase` — 取消时保留实际运行 phase（非 0），且 `save` 被调用
- `test_cancelled_task_defaults_phase_when_orchestrator_did_not_set` — orchestrator 未设 error_phase（None）时，runner fallback 到 `_derive_error_phase()` 或 0，结果必须是 `int`（非 None）

## 适用场景

- 任何使用 `asyncio.Task` 执行长时间后台任务的系统
- DB 状态作为"单一真相源"但 Task 生命周期与之脱节的架构
- 前端通过轮询 status API 获取进度
