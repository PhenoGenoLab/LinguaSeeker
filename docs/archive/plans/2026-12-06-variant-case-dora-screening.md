# Variant-case DORA 文献筛选替换 — R1

**Status:** completed
**Created:** 2026-12-06
**Completed:** 2026-12-06

实现与本地验证完成；生产配置默认关闭，部署模型服务后显式开启。

## 目标

把两处文献筛选从 LLM 判定换成本地 `lanshi/variant-case-dora`：

1. 产品在线获取（`DocumentAcquisitionService`）的下载后筛选；
2. `benchmark/runners/filter_variant_evidence.py` 两级级联的 Tier 2。

保留判据为两个头同时阳性：`case`（病例报告/系列）且 `variant`（报告具体遗传变异）。

## 组件

```mermaid
flowchart LR
  A[lit-acquisition / MCP literature] --> B[PDF downloads]
  B --> C[acquisition.screening]
  C -->|MCP streamable HTTP| D[variant-case-mcp container]
  D --> E[case head + variant head]
  E -->|both positive| F[keep]
  E -->|otherwise| G[drop + audit]
```

| 位置 | 变更 |
| --- | --- |
| `backend/src/core/adapters/mcp/variant_case.py` | 新增 MCP 客户端，严格校验 `documents[].case/variant.{score,decision,threshold}` |
| `backend/src/core/tools/acquisition/screening.py` | PDF 文本抽取、语言判定、双头接受逻辑、失败保留 |
| `backend/src/core/tools/acquisition/service.py` | 主题/ MCP 文献路由下载后筛选；启用筛选时关闭 SDK LLM 相关性门 |
| `backend/src/core/tools/acquisition/identifier.py` | 精确标识符 PDF 身份校验后增加同一筛选 |
| `backend/src/core/config.py` | `mcp.variant_case`、`screening` 配置域 |
| `benchmark/runners/filter_variant_evidence.py` | Tier 2 默认走 MCP，`--classifier llm` 保留旧路径 |
| `deploy/variant-case-mcp/` | 容器化 MCP 模型服务、Dockerfile、compose、README |

## 配置

```yaml
mcp_variant_case:
  enabled: true
  transport: "streamable_http"
  url: "http://127.0.0.1:8010/mcp"
  tool: "classify_documents"
  timeout: 120.0

screening:
  enabled: true
  require_case: true
  require_variant: true
  max_pages: 8
  max_chars: 12000
```

两个开关同时为真才生效。默认值为 `false`，因此未部署模型服务时行为不变。

## 判定与阈值

模型服务按语言选阈值：

- 默认（多语种）：`case 0.877`、`variant 0.687`；
- `zh`：`case 0.823`、`variant 0.935`。

分数先按发布配置的温度（case 0.35、variant 0.3）校准。落在 review margin 内的分数返回 `insufficient` / `variant_review`，不作为阳性接受。

## 失败语义

- MCP 不可达 / 返回格式错误：保留全部文档，附 `screening_unavailable` 警告，并记录审计。
- PDF 文本层为空：保留并附 `screening_text_unavailable`；扫描件不因抽取失败被丢弃。
- 全部文档被拒：获取结果 `success=false`，`error_code="screening_rejected"`。
- `request.relevance_gate=false`：完全跳过筛选，保留原请求语义。
- 显式 `literature_types`：仍走 SDK 类型门；variant-case 只覆盖病例/变异判据，不冒充类型分类器。

## 验证

| 检查 | 结果 |
| --- | --- |
| 定向 pytest（acquisition、identifier、MCP、screening） | 48 passed |
| Ruff（后端改动文件） | passed |
| 本地权重预测（3 篇：病例/综述/中文病例） | 双头输出正常；综述被 `case` 头拒绝 |
| MCP 端到端（服务 + 后端客户端） | `case_variant` / `non-case_variant` 解码正确，耗时 51.3s（CPU，首次加载含 33s） |
| 容器 + 开发配置开启 | 正式镜像 `lingua-seeker/variant-case-mcp:1.0.0`；容器 `variant-case-mcp-variant-case-mcp-1` 运行于 `127.0.0.1:8010`；开发配置 `mcp_variant_case.enabled=true`、`screening.enabled=true` |
| 产品获取路径（真实容器） | 病例 PDF 保留、综述 PDF 拒绝；审计 `accepted`/`rejected`；SDK `relevance_gate=false`；首请求 6.8s |
| benchmark Tier 2（真实容器） | 病例 `keep`、综述 `reject`；`tier2_kept=1`、`tier2_rejected=1`、`tier2_errors=0` |

### 镜像构建说明

`docker compose build` 直接失败：Docker 客户端 `~/.docker/config.json` 的代理指向
`172.17.0.1:7890`，构建网络无法连接该地址。用 host 网络并显式覆盖代理构建成功：

```bash
docker build --network=host \
  --build-arg HTTP_PROXY=http://127.0.0.1:7890 \
  --build-arg HTTPS_PROXY=http://127.0.0.1:7890 \
  --build-arg http_proxy=http://127.0.0.1:7890 \
  --build-arg https_proxy=http://127.0.0.1:7890 \
  --build-arg NO_PROXY=localhost,127.0.0.1 \
  --build-arg no_proxy=localhost,127.0.0.1 \
  -t lingua-seeker/variant-case-mcp:1.0.0 .
```

容器以离线标志运行（`HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1`），首次请求不再解析
Hugging Face 远端；模型从挂载的 `/models/hf/variant-case-dora` 加载。

## 风险

- CPU 首次加载约 33s、3 篇推理约 38s；容器应预热或使用 GPU，并把 MCP timeout 设为 ≥120s。
- 模型对综述仍可能给 `variant` 高分（本地综述样本 0.949）；`case ∧ variant` 联合条件依赖 `case` 头拦截。
- 中文阈值与英文不同，禁止复用 `0.687`。
- 阈值按部署人群标定；阳性率变化时需用训练仓库 `calibrate_thresholds.py` 重标。
