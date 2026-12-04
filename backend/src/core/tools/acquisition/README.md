# Document Acquisition 文档采集

> 统一文档采集门面，支持本地文件上传和在线文献搜索/下载两种来源。

## 概述

`DocumentAcquisitionService.acquire(request)` 统一处理本地上传、标识符获取和主题检索。本地文件继续验证、哈希和存储；主题检索沿用 `lit-acquisition` 的查询、下载与相关性判断。明确 PMID、PMCID 或 DOI 时，不把编号送给搜索词翻译模型。

## 结构

```
document_acquisition/
├── __init__.py          # 导出 Service、Request、Result、Source 枚举
├── contracts.py         # 统一数据类型定义（Item/RouteInfo 复用 lit_acquisition 模型）
├── service.py           # DocumentAcquisitionService 门面
├── core.py              # 标识符归一化、候选投影与 PDF 身份校验
├── identifier.py        # 精确查询、全文来源回退和审计记录
├── README.md
└── local_upload/        # 本地文件上传子模块
    ├── contracts.py     # LocalUploadedFile、LocalStoredFile、LocalUploadResult
    ├── service.py       # 验证与存储逻辑
    └── workflow.py      # upload_document() 入口
```

网络调用复用锁定版本 `lit-acquisition==0.4.1` 的提供商接口与安全下载器。应用启动时由 `src/api/wiring.py::_configure_lit_acquisition()` 桥接后端配置；不要求修改 `site-packages`。

## 核心组件

### contracts.py — 统一数据类型

- **`AcquisitionSource`**：枚举 `LOCAL` / `ONLINE`
- **`DocumentDownloadEntry`**：单个在线下载结果，含 `file_path`、`pdf_url`、`pre_parsed_markdown`（可跳过 MinerU 重解析）
- **`DocumentAcquisitionRequest`**：统一请求，覆盖本地上传（filename/content）和在线获取（query/identifiers/limit/proxy 等）全部参数
- **`DocumentAcquisitionResult`**：统一响应，含 `stored_file`（本地）或 `items`/`downloads`（在线）、`route` 路由信息、`cached` 标志

### service.py — 门面服务

- **`DocumentAcquisitionService`**：统一入口
  - `acquire(request)` -> 根据 `source` 分发到 `_handle_upload()` 或 `_handle_literature()`
  - 本地上传：委托 `local_upload` 模块，支持去重（SHA-256）
  - 明确标识符：Europe PMC 先查，按标识符类型备选 PubMed、PMC 或 Crossref。仅采信回传相同标识符的元数据；PDF 需通过首页或标题元数据的题名校验。
  - 同一文献依次尝试 PMC 开放归档、开放获取链接、PMC 网页镜像和出版方；在任务时限内回退，暂时性下载故障最多额外重试一次。扫描版等无法确认身份的 PDF 不进入证据提取。显式文献类型限制仍独立执行。
  - 主题检索：自由文本且语言为 `auto` 时仍走 SDK 多语种检索。逐份相关性理由由 SDK 控制，当前主题审计仅保留 SDK 返回的候选清单。
  - 运行级审计在成功和失败时均写入 `pipeline_run_states.state_json.acquisition_audit`；用户可在该运行的 `/api/v1/pipeline/runs/{id}/observability` 查看候选、取得全文的尝试与拒绝原因。独立 `/api/v1/pipeline/acquire` 返回审计，但不创建运行或持久化状态。

## 数据流

```
DocumentAcquisitionRequest
        ↓
DocumentAcquisitionService.acquire()
        ├── LOCAL → local_upload.upload_document()
        │           → validate → SHA-256 → store → LocalStoredFile
        │
        └── ONLINE ┬─ 明确标识符 → 精确解析 → 下载并校验 PDF 身份
                   └─ 主题 → lit-acquisition 检索与过滤
        ↓
DocumentAcquisitionResult
```

## 使用

```python
from src.core.tools.acquisition import (
    DocumentAcquisitionService, DocumentAcquisitionRequest, AcquisitionSource
)

svc = DocumentAcquisitionService()

# 本地上传
result = await svc.acquire(DocumentAcquisitionRequest(
    source=AcquisitionSource.LOCAL,
    filename="paper.pdf",
    content=paper_bytes,
))

# 在线搜索
result = await svc.acquire(DocumentAcquisitionRequest(
    action="search",
    source=AcquisitionSource.ONLINE,
    query="BRCA1 variant classification",
    limit=20,
    language="auto",
))
```

只验证获取阶段，不触发解析或模型提取：向本地 `/api/v1/pipeline/run` 提交 `{"source_type":"online","mode":"phase","target_phase":1,"identifiers":["28499369"]}`。核对 `/status` 和 `/observability`，而不是仅检查创建请求是否返回 HTTP 202。
