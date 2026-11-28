# libs — 本地共享库（`backend/libs/`）

> 只剩纯 Python 本地库。Rust 原生扩展已发布为独立 wheel，不再在本仓库维护源码。

## 目录

```
backend/libs/
├── config-loader/    # acmg-config-loader：分层 YAML 配置加载器（pure Python）
└── lit-acquisition/  # 文献获取 SDK 源码（pyproject 仍按发布版本安装）
```

`backend/pyproject.toml` 通过路径依赖引用 config-loader：

```toml
acmg-config-loader = { path = "libs/config-loader", editable = true }
```

## Rust 原生扩展

`rust_io`（含 `rust_io.net`、`rust_io.files`）通过 PyPI 安装：

```toml
# backend/pyproject.toml
"rust-io>=0.3.0,<1.0.0",
```

```bash
uv sync                                # 安装
uv run python -c "import rust_io.net, rust_io.files"
```

- 包主页：`https://pypi.org/project/rust-io/`
- 平台覆盖：CPython 3.12–3.15；Linux x86_64/aarch64（manylinux_2_17、musllinux_1_2）、macOS x86_64/arm64、Windows x64
- 源码与发布流程在发布仓库（`github.com/lanshi17/LinguaSeeker`），不在本仓库
- 可用性探测与降级封装：`backend/src/utils/rust_io.py`

升级方式：改 `backend/pyproject.toml` 的版本约束 → `uv lock` → 跑
`uv run python -c "import rust_io.net, rust_io.files"` 冒烟。

## config-loader

```bash
cd backend/libs/config-loader
uv run pytest
```

`backend/src/core/config.py` 直接 `from acmg_config_loader import ...`。
