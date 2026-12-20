"""Check the deployable configuration without opening a local vault."""

import json
import os
from pathlib import Path
import shutil
import subprocess
from unittest.mock import patch
from uuid import uuid4

import pytest
from acmg_config_loader import load_backend_config_into_env
from src.core.config import PGVECTOR_DIMENSION, Settings

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("environment", ["development", "staging", "production"])
def test_inference_configuration_matches_project_policy(environment, tmp_path):
    root = ROOT / "deploy/backend/config"
    for relative in ("defaults/main.yaml", f"environments/{environment}.yaml"):
        target = tmp_path / "config" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / relative, target)
    env = {
        "ENVIRONMENT": environment,
        "API_KEY": uuid4().hex,
        "SESSION_SIGNING_KEY": uuid4().hex,
        "REDIS_PASSWORD": uuid4().hex,
    }
    with patch.dict(os.environ, env, clear=True):
        load_backend_config_into_env(tmp_path)
        config = Settings()
        assert config.environment == environment
        assert config.embedding.model == config.embedding.remote_model == "BAAI/bge-m3"
        assert config.embedding.dimension == PGVECTOR_DIMENSION == 1024
        assert config.rerank.model == config.rerank.remote_model == "BAAI/bge-reranker-v2-m3"
    policy = (ROOT / "AGENTS.md").read_text()
    assert f"Embedding：`{config.embedding.model}`" in policy
    assert f"Rerank：`{config.rerank.model}`" in policy


@pytest.mark.parametrize("environment", ["staging", "production"])
@pytest.mark.parametrize("from_environment", [False, True])
def test_compose_credentials_can_come_from_environment_or_vault(environment, from_environment):
    env = {"PATH": os.environ["PATH"], "POSTGRES_PASSWORD": uuid4().hex, "REDIS_PASSWORD": uuid4().hex}
    env.update(POSTGRES_HOST="postgres.invalid", REDIS_HOST="redis.invalid")
    if from_environment:
        env.update(API_KEY=uuid4().hex, SESSION_SIGNING_KEY=uuid4().hex)
    path = ROOT / "deploy/backend" / environment / "docker-compose.yml"
    result = subprocess.run(
        ["docker", "compose", "--env-file", os.devnull, "-f", str(path), "config", "--format", "json"],
        env=env,
        text=True,
        capture_output=True,
        check=True,
    )
    service = json.loads(result.stdout)["services"]["backend"]
    for key in ("API_KEY", "SESSION_SIGNING_KEY"):
        assert service["environment"].get(key) == env.get(key)
    assert any(
        volume["target"].endswith(f"/vault/{environment}.yaml") and volume["read_only"] for volume in service["volumes"]
    )
    assert service["ports"][0]["host_ip"] == "127.0.0.1"
