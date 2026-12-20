#!/bin/bash
# ============================================================================
# 批量处理 filtered 目录下的所有 PDF 文献
# 使用 mimo 模型配置通过 pipeline API 处理
#
# Usage:
#   MIMO_API_KEY="..." bash scripts/pipeline/run_filtered_batch.sh [--dry-run] [--concurrency N]
# ============================================================================

set -euo pipefail

# ── 配置 ──────────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

EVAL_ROOT="$PROJECT_ROOT/../eval"
if [[ ! -d "$EVAL_ROOT" && -d "$PROJECT_ROOT/../LinguaSeeker_eval" ]]; then
    EVAL_ROOT="$PROJECT_ROOT/../LinguaSeeker_eval"
fi
EVAL_DATA="${LINGUASEEKER_EVAL_BENCHMARK_ROOT:-$EVAL_ROOT/benchmark}"
INPUT_DIR="${INPUT_DIR:-$EVAL_DATA/runners/downloads/filtered}"
if [[ ! -d "$INPUT_DIR" ]]; then
    echo "Filtered PDFs missing. Set INPUT_DIR or LINGUASEEKER_EVAL_BENCHMARK_ROOT." >&2
    exit 2
fi
umask 077
if [[ " $* " == *" --dry-run "* ]]; then
    find "$INPUT_DIR" -type f -iname "*.pdf" -print
    exit 0
fi

mkdir -p "$PROJECT_ROOT/data"
exec 9>"$PROJECT_ROOT/data/filtered_batch.lock"
if ! flock -n 9; then
    echo "A filtered batch is already running." >&2
    exit 1
fi
STATE_FILE="${PROJECT_ROOT}/data/filtered_batch_state.jsonl"
LOG_FILE="${PROJECT_ROOT}/logs/filtered_batch_$(date +%Y%m%d_%H%M%S).log"

# 前端↔后端认证密钥：从 dev vault 读取，与前端 API_KEY 一致。
# 不硬编码到脚本（脚本已纳入 git），避免密钥泄露到版本控制。
DEV_VAULT="${PROJECT_ROOT}/deploy/backend/config/vault/development.yaml"
if [ ! -f "$DEV_VAULT" ]; then
    echo "ERROR: dev vault not found: $DEV_VAULT" >&2
    exit 1
fi
# 提取顶层 api_key（取首个匹配，去引号）
FRONTEND_API_KEY="$(grep -E '^api_key:' "$DEV_VAULT" | head -1 | sed -E 's/^api_key:[[:space:]]*"?([^"]*)"?.*/\1/')"
if [ -z "$FRONTEND_API_KEY" ]; then
    echo "ERROR: could not read api_key from $DEV_VAULT" >&2
    exit 1
fi

# 模型密钥必须从调用环境注入，禁止写入此 Git 跟踪脚本或临时 vault 文件。
if [ -z "${MIMO_API_KEY:-}" ]; then
    echo "ERROR: MIMO_API_KEY must be set in the environment." >&2
    exit 1
fi
MIMO_API_KEYS_JSON="$(printf '["%s"]' "$MIMO_API_KEY")"

# 模型配置
MIMO_BASE_URL="https://llm-jkbw4lmh2jpi2979.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
FAST_MODEL="qwen3.7-flash"
REASON_MODEL="qwen3.7-plus"

# 默认参数
CONCURRENCY=2
SUBMIT_SPACING=8.0
POLL_INTERVAL=30.0
EXTRACTION_PROFILE="none"
EXTRACTION_MODE="broad"

# ── 解析参数 ──────────────────────────────────────────────────────────────
for arg in "$@"; do
    case "$arg" in
        --concurrency=*)
            CONCURRENCY="${arg#*=}"
            ;;
        --concurrency)
            shift
            CONCURRENCY="${1:-$CONCURRENCY}"
            ;;
    esac
done

# ── 前置检查 ──────────────────────────────────────────────────────────────
PDF_COUNT=$(find "$INPUT_DIR" -iname "*.pdf" -type f | wc -l)
echo "============================================"
echo "  批量处理 filtered 文献"
echo "============================================"
echo "  输入目录: $INPUT_DIR"
echo "  PDF 数量: $PDF_COUNT"
echo "  并发数:   $CONCURRENCY"
echo "  模型:     $FAST_MODEL / $REASON_MODEL"
echo "  API:      $MIMO_BASE_URL"
echo "============================================"

if [ "$PDF_COUNT" -eq 0 ]; then
    echo "No PDF files found. Exiting."
    exit 0
fi

# ── 创建日志目录 ──────────────────────────────────────────────────────────
mkdir -p "$(dirname "$LOG_FILE")"

# ── 启动后端 ──────────────────────────────────────────────────────────────
echo "[1/2] Starting backend with mimo configuration..."

# 设置环境变量
export ENVIRONMENT="development"
export FAST_LLM_BASE_URL="${MIMO_BASE_URL}"
export FAST_LLM_API_KEY="${MIMO_API_KEY}"
export FAST_LLM_API_KEYS="${MIMO_API_KEYS_JSON}"
export FAST_LLM_MODEL="${FAST_MODEL}"
export REASONING_LLM_BASE_URL="${MIMO_BASE_URL}"
export REASONING_LLM_API_KEY="${MIMO_API_KEY}"
export REASONING_LLM_API_KEYS="${MIMO_API_KEYS_JSON}"
export REASONING_LLM_MODEL="${REASON_MODEL}"
export CHAT_LLM_BASE_URL="${MIMO_BASE_URL}"
export CHAT_LLM_API_KEY="${MIMO_API_KEY}"
export CHAT_LLM_API_KEYS="${MIMO_API_KEYS_JSON}"
export CHAT_LLM_MODEL="${FAST_MODEL}"
export TRANSLATION_LLM_REMOTE_BASE_URL="${MIMO_BASE_URL}"
export TRANSLATION_LLM_REMOTE_API_KEY="${MIMO_API_KEY}"
export TRANSLATION_LLM_REMOTE_API_KEYS="${MIMO_API_KEYS_JSON}"
export TRANSLATION_LLM_REMOTE_MODEL="${FAST_MODEL}"
# Lower reasoning effort to prevent thinking-chain from consuming the entire
# 4096 output-token budget before the JSON extraction payload is emitted.
export REASONING_LLM_REASONING_EFFORT="low"
# 批处理通过环境变量与后端共享认证配置。
export API_KEY="${FRONTEND_API_KEY}"

# 启动后端（后台运行）
cd "$PROJECT_ROOT"
# Refuse an occupied port instead of stopping a process owned by another run.
uv run --no-project python -c 'import socket
with socket.socket() as sock:
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 8000))'
echo "  Starting backend server..."
nohup uv run uvicorn app.main:app \
    --host 127.0.0.1 \
    --port 8000 \
    --workers 1 \
    9>&- > "${PROJECT_ROOT}/logs/batch_backend.log" 2>&1 &
BACKEND_PID=$!

backend_running() {
    jobs -pr | grep -Fxq "$BACKEND_PID"
}

stop_batch_backend() {
    if backend_running; then
        kill "$BACKEND_PID"
        wait "$BACKEND_PID" || :
    fi
}
trap stop_batch_backend EXIT
echo "  Backend started (PID: $BACKEND_PID)"

# 等待后端启动
echo "  Waiting for backend to be ready..."
for i in $(seq 1 30); do
    if ! backend_running; then
        echo "ERROR: batch backend exited before startup." >&2
        exit 1
    fi
    if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8000/api/v1/health > /dev/null 2>&1 && backend_running; then
        echo "  Backend is ready."
        break
    fi
    if [ "$i" -eq 30 ]; then
        echo "ERROR: Backend failed to start within 30 seconds."
        echo "Check logs: ${PROJECT_ROOT}/logs/batch_backend.log"
        exit 1
    fi
    sleep 1
done

# ── 运行批处理 ────────────────────────────────────────────────────────────
echo "[2/2] Starting batch processing..."
echo ""

uv run python scripts/pipeline/run_document_batch.py \
    --input-dir "$INPUT_DIR" \
    --base-url http://127.0.0.1:8000 \
    --state "$STATE_FILE" \
    --log-file "$LOG_FILE" \
    --concurrency "$CONCURRENCY" \
    --submit-spacing "$SUBMIT_SPACING" \
    --poll-interval "$POLL_INTERVAL" \
    --extraction-profile "$EXTRACTION_PROFILE" \
    --extraction-mode "$EXTRACTION_MODE" \
    --extensions ".pdf" \
    --retry-failed

echo "Batch processing completed successfully."
echo "State file: $STATE_FILE"
echo "Log file:   $LOG_FILE"
if [[ -t 0 ]] && backend_running; then
    read -r -p "Stop the backend server? [y/N] " -n 1
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        trap - EXIT
        echo "Backend still running (PID: $BACKEND_PID)"
    fi
fi
