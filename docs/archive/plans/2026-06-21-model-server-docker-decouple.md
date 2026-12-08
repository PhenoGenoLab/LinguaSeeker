# Model Server Docker Decouple — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Split the monolithic model-server (port 8001, 4 GPU services sharing one process) into 4 independent Docker containers — embedding, rerank, vlm, doc-parse — each with its own port, Dockerfile, and volume-mounted model weights.

**Architecture:** The existing `services/model-server/app/` domain code is reused as-is. Four new entry-point scripts (`main_embedding.py`, etc.) each boot a FastAPI app with a single service's router. Each has a Dockerfile based on the official `vllm/vllm-openai` image (embedding, rerank) or a custom MinerU image (vlm, doc-parse). Model weights are mounted from a shared host directory (`/opt/lingua-seeker-data/models/`) into each container as read-only volumes. Docker Compose orchestrates all 4 containers for local dev; Ansible templates manage production deployment.

**Tech Stack:** Docker, Docker Compose, vLLM (>=0.8.0), MinerU (>=3.3.0), FastAPI, NVIDIA Container Toolkit, Ansible.

---

## Target Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  Host: /opt/lingua-seeker-data/models/                          │
│  ├── embedding/Qwen--Qwen3-Embedding-0.6B/                     │
│  ├── rerank/BAAI--bge-reranker-v2-m3/                           │
│  └── vlm/opendatalab--MinerU2.5-Pro-2604-1.2B/                  │
└─────────────────────────────────────────────────────────────────┘
         │ read-only mount             │ read-only mount
         ▼                             ▼
┌──────────────────┐  ┌──────────────────┐
│ model-embedding  │  │  model-rerank    │
│ :8002            │  │  :8003           │
│ vllm/vllm-openai │  │  vllm/vllm-openai│
│ /v1/embeddings   │  │  /v1/rerank      │
│ /health          │  │  /health         │
└──────────────────┘  └──────────────────┘

┌──────────────────┐  ┌──────────────────┐
│   model-vlm      │  │  model-doc-parse │
│   :8004          │  │  :8005           │
│   custom image   │  │  custom image    │
│ /v1/chat/complet │  │  /file_parse     │
│ /health          │  │  /health         │
└──────────────────┘  └──────────────────┘
```

**Port assignment:**

| Container | Port | Endpoint(s) | Base Image |
|---|---|---|---|
| model-embedding | 8002 | `POST /v1/embeddings`, `GET /health` | `vllm/vllm-openai` |
| model-rerank | 8003 | `POST /v1/rerank`, `GET /health` | `vllm/vllm-openai` |
| model-vlm | 8004 | `POST /v1/chat/completions`, `GET /health` | Custom (MinerU + vLLM) |
| model-doc-parse | 8005 | `POST /file_parse`, `GET /health` | Custom (MinerU) |

**Backward compatibility:** The original monolithic `model-server` (port 8001) remains untouched as a fallback. Users can run either the monolith or the 4-container setup.

---

## Prerequisites

- NVIDIA GPU with CUDA 12+ drivers installed on host
- Docker Engine 24+ with NVIDIA Container Toolkit (`nvidia-ctk`)
- `docker compose` v2 (compose plugin)
- Model weights pre-downloaded to `/opt/lingua-seeker-data/models/`

### Model Weight Pre-Download (one-time)

```bash
# Create model directories
sudo mkdir -p /opt/lingua-seeker-data/models/{embedding,rerank,vlm}

# Download embedding model
huggingface-cli download Qwen/Qwen3-Embedding-0.6B \
  --local-dir /opt/lingua-seeker-data/models/embedding/Qwen--Qwen3-Embedding-0.6B

# Download rerank model
huggingface-cli download BAAI/bge-reranker-v2-m3 \
  --local-dir /opt/lingua-seeker-data/models/rerank/BAAI--bge-reranker-v2-m3

# Download VLM/MinerU model
huggingface-cli download opendatalab/MinerU2.5-Pro-2604-1.2B \
  --local-dir /opt/lingua-seeker-data/models/vlm/opendatalab--MinerU2.5-Pro-2604-1.2B
```

---

## Task 1: Create Per-Service Entry Points

**Goal:** 4 thin `main_*.py` scripts, each booting a FastAPI app with one service's router.

**Files:**
- Create: `services/model-server/main_embedding.py`
- Create: `services/model-server/main_rerank.py`
- Create: `services/model-server/main_vlm.py`
- Create: `services/model-server/main_doc_parse.py`

### Step 1: Write `main_embedding.py`

```python
[已省略 49 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Embedding-only model server entry point.
```

### Step 2: Write `main_rerank.py`

```python
[已省略 48 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Rerank-only model server entry point.
```

### Step 3: Write `main_vlm.py`

```python
[已省略 61 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""VLM / MinerU image extraction server entry point.
```

### Step 4: Write `main_doc_parse.py`

```python
[已省略 49 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""MinerU document parsing server entry point.
```

### Step 5: Verify each entry point imports correctly

```bash
cd services/model-server
uv run python -c "import main_embedding; print('embedding OK')"
uv run python -c "import main_rerank; print('rerank OK')"
uv run python -c "import main_doc_parse; print('doc_parse OK')"
# VLM exits if DOC_PARSE_MODEL_ID is empty — test with env var:
DOC_PARSE_MODEL_ID=opendatalab/MinerU2.5-Pro-2604-1.2B uv run python -c "import main_vlm; print('vlm OK')"
```

### Step 6: Commit

```bash
git add services/model-server/main_embedding.py services/model-server/main_rerank.py \
        services/model-server/main_vlm.py services/model-server/main_doc_parse.py
git commit -m "feat(model-server): add per-service entry points for Docker decoupling"
```

---

## Task 2: Create Dockerfiles

**Goal:** 4 Dockerfiles — 2 based on `vllm/vllm-openai`, 2 custom for MinerU.

**Files:**
- Create: `services/model-server/docker/embedding.Dockerfile`
- Create: `services/model-server/docker/rerank.Dockerfile`
- Create: `services/model-server/docker/vlm.Dockerfile`
- Create: `services/model-server/docker/doc-parse.Dockerfile`
- Create: `services/model-server/docker/.dockerignore`

### Step 1: Create `.dockerignore`

```bash
mkdir -p services/model-server/docker
```

Create `services/model-server/docker/.dockerignore`:
```
__pycache__
*.pyc
.venv
.git
logs/
*.log
tests/
```

### Step 2: Write `embedding.Dockerfile`

```dockerfile
[已省略 30 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# ── Embedding Server ──────────────────────────────────────────────────
```

### Step 3: Write `rerank.Dockerfile`

```dockerfile
[已省略 27 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# ── Rerank Server ─────────────────────────────────────────────────────
```

### Step 4: Write `vlm.Dockerfile`

```dockerfile
[已省略 34 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# ── VLM (MinerU Image Extraction) Server ─────────────────────────────
```

### Step 5: Write `doc-parse.Dockerfile`

```dockerfile
[已省略 31 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# ── Doc Parse (MinerU PDF Parsing) Server ─────────────────────────────
```

### Step 6: Verify Dockerfiles build (no GPU needed for syntax check)

```bash
cd services/model-server
# Dry-run: just check Dockerfile syntax
docker build --check -f docker/embedding.Dockerfile . 2>&1 || true
```

### Step 7: Commit

```bash
git add services/model-server/docker/
git commit -m "feat(model-server): add Dockerfiles for 4-service container split"
```

---

## Task 3: Create Docker Compose for Local Dev

**Goal:** `docker-compose.model-server.yml` orchestrating all 4 containers with GPU access, health checks, and volume mounts.

**Files:**
- Create: `services/model-server/docker-compose.model-server.yml`

### Step 1: Write `docker-compose.model-server.yml`

```yaml
[已省略 134 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# ── Model Server — 4-Container Setup ─────────────────────────────────
```

### Step 2: Validate compose file syntax

```bash
cd services/model-server
docker compose -f docker-compose.model-server.yml config --quiet
echo "Compose file valid: $?"
```

### Step 3: Commit

```bash
git add services/model-server/docker-compose.model-server.yml
git commit -m "feat(model-server): add Docker Compose for 4-container setup"
```

---

## Task 4: Update Backend Config for Multi-Port Model Server

**Goal:** Set default URLs for each per-service endpoint in the backend config, so the backend knows where to reach each container.

**Files:**
- Modify: `backend/config/defaults/main.yaml`
- Modify: `backend/src/core/config.py`

### Step 1: Add per-service URL defaults to `main.yaml`

In `backend/config/defaults/main.yaml`, add under the existing `mineru:` block:

```yaml
# ── Model Server Per-Service URLs ─────────────────────────────────────
# When running the 4-container Docker setup, set these to the per-service ports.
# When running the monolithic model-server (port 8001), leave these empty
# and the providers will fall back to the monolith URL.
embedding:
  base_url: ""  # e.g. "http://localhost:8002" for Docker setup

rerank:
  base_url: ""  # e.g. "http://localhost:8003" for Docker setup

mineru:
  local_model_server_url: "http://localhost:8004"  # VLM container (was 8001)
```

### Step 2: Verify the config loads correctly

```bash
cd backend
uv run python -c "
from src.core.config import get_config
cfg = get_config()
print(f'embedding.base_url = {cfg.embedding.base_url!r}')
print(f'rerank.base_url = {cfg.rerank.base_url!r}')
print(f'parse_document.mineru_local_model_server_url = {cfg.parse_document.mineru_local_model_server_url!r}')
"
```

### Step 3: Commit

```bash
git add backend/config/defaults/main.yaml
git commit -m "feat(backend): add per-service model-server URL config for Docker setup"
```

---

## Task 5: Add Ansible Role for Docker Model Server

**Goal:** New Ansible role `model-server-docker` that deploys the 4-container setup via Docker Compose, replacing the old systemd-based `model-server` role.

**Files:**
- Create: `deploy/ansible/roles/model-server-docker/tasks/main.yml`
- Create: `deploy/ansible/roles/model-server-docker/templates/docker-compose.model-server.yml.j2`
- Create: `deploy/ansible/roles/model-server-docker/handlers/main.yml`
- Modify: `deploy/ansible/playbooks/site.yml` (add model-server-docker play)

### Step 1: Write `tasks/main.yml`

```yaml
[已省略 89 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# ── Model Server (Docker Compose — 4 containers) ────────────────────
```

### Step 2: Write `templates/docker-compose.model-server.yml.j2`

Same as `services/model-server/docker-compose.model-server.yml` but with Jinja2 variables:

```yaml
[已省略 122 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：services:
```

### Step 3: Write `handlers/main.yml`

```yaml
---
- name: Restart model-server-docker
  command:
    cmd: docker compose -f docker-compose.model-server.yml restart
    chdir: "{{ project_root }}/services/model-server"
```

### Step 4: Update `deploy/ansible/playbooks/site.yml`

Replace the `model-server` play with a variable-gated choice:

```yaml
# ── Model Server ────────────────────────────────────────────────────
- name: Deploy Model Server
  hosts: app
  become: yes
  roles:
    - role: "{{ 'model-server-docker' if model_server_deployment | default('docker') == 'docker' else 'model-server' }}"
  tags: [model-server]
```

### Step 5: Add deployment mode variable to inventory

In `deploy/ansible/inventories/production/group_vars/all.yml`, add:

```yaml
# Model server deployment mode: "docker" (4 containers) or "systemd" (monolith)
model_server_deployment: "docker"
```

### Step 6: Commit

```bash
git add deploy/ansible/roles/model-server-docker/ deploy/ansible/playbooks/site.yml
git commit -m "feat(ansible): add model-server-docker role for 4-container deployment"
```

---

## Task 6: Write Integration Tests

**Goal:** Verify each container responds correctly to its API endpoint.

**Files:**
- Create: `services/model-server/tests/test_per_service_entrypoints.py`

### Step 1: Write tests for each entry point

```python
[已省略 59 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for per-service entry points — verify each boots a single-service FastAPI app."""
```

### Step 2: Run tests

```bash
cd services/model-server
uv run pytest tests/test_per_service_entrypoints.py -v
```

### Step 3: Commit

```bash
git add services/model-server/tests/test_per_service_entrypoints.py
git commit -m "test(model-server): add per-service entry point wiring tests"
```

---

## Task 7: Update Documentation

**Goal:** Update README and relevant docs to describe the 4-container architecture.

**Files:**
- Modify: `services/model-server/README.md`
- Modify: `deploy/mineru-api/README.md`

### Step 1: Add 4-container section to `services/model-server/README.md`

Add a new section after the existing "Architecture" section:

```markdown
## Docker Deployment (4-Container Split)

For production or multi-GPU setups, run each model service as an independent Docker container:

```bash
# Pre-download model weights (one-time)
huggingface-cli download Qwen/Qwen3-Embedding-0.6B \
  --local-dir /opt/lingua-seeker-data/models/embedding/Qwen--Qwen3-Embedding-0.6B
huggingface-cli download BAAI/bge-reranker-v2-m3 \
  --local-dir /opt/lingua-seeker-data/models/rerank/BAAI--bge-reranker-v2-m3
huggingface-cli download opendatalab/MinerU2.5-Pro-2604-1.2B \
  --local-dir /opt/lingua-seeker-data/models/vlm/opendatalab--MinerU2.5-Pro-2604-1.2B

# Start all 4 containers
docker compose -f docker-compose.model-server.yml up -d

# Check health
curl http://localhost:8002/health  # embedding
curl http://localhost:8003/health  # rerank
curl http://localhost:8004/health  # VLM
curl http://localhost:8005/health  # doc-parse
```

| Container | Port | Endpoint | Model |
|---|---|---|---|
| model-embedding | 8002 | `POST /v1/embeddings` | Qwen3-Embedding-0.6B |
| model-rerank | 8003 | `POST /v1/rerank` | bge-reranker-v2-m3 |
| model-vlm | 8004 | `POST /v1/chat/completions` | MinerU2.5-Pro |
| model-doc-parse | 8005 | `POST /file_parse` | MinerU2.5-Pro |

Model weights are volume-mounted from `/opt/lingua-seeker-data/models/` (read-only).
```

### Step 2: Update `deploy/mineru-api/README.md`

Update to reflect the new Docker-based architecture:

```markdown
# MinerU Document Parsing (Docker)

MinerU parsing runs as two independent Docker containers:

- **model-vlm** (port 8004): Image extraction via VLM (`/v1/chat/completions`)
- **model-doc-parse** (port 8005): Full PDF parsing (`/file_parse`)

Both use the `opendatalab/MinerU2.5-Pro-2604-1.2B` model, mounted from `/opt/lingua-seeker-data/models/vlm/`.

## Quick Start

```bash
# From project root
docker compose -f services/model-server/docker-compose.model-server.yml up -d model-vlm model-doc-parse
```

## Backend Configuration

```yaml
# backend/config/defaults/main.yaml
mineru:
  local_model_server_url: "http://localhost:8004"  # VLM container
```
```

### Step 3: Commit

```bash
git add services/model-server/README.md deploy/mineru-api/README.md
git commit -m "docs: update README for 4-container model server architecture"
```

---

## Verification Checklist

After completing all tasks:

```bash
# 1. All per-service entry points import cleanly
cd services/model-server
uv run python -c "import main_embedding; print('OK')"
uv run python -c "import main_rerank; print('OK')"
uv run python -c "import main_doc_parse; print('OK')"

# 2. Tests pass
uv run pytest tests/test_per_service_entrypoints.py -v

# 3. Docker Compose file validates
docker compose -f docker-compose.model-server.yml config --quiet

# 4. Ansible templates validate (dry-run)
cd deploy/ansible
ansible-playbook playbooks/site.yml --check --tags model-server

# 5. Backend config loads with new defaults
cd backend
uv run python -c "from src.core.config import get_config; print(get_config().embedding.base_url)"
```

---

## Rollback Plan

The original monolithic `model-server` (port 8001) is untouched. To revert:

1. Set `model_server_deployment: "systemd"` in Ansible inventory
2. Set backend config URLs back to `http://localhost:8001`
3. Restart the monolith: `systemctl restart acmg-model-server`
