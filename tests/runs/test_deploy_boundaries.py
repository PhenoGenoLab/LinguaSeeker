"""Replay the workflow against synthetic Git revisions and an isolated Docker double."""

from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


@pytest.fixture
def host(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "-q", "-b", "master")
    git(source, "config", "user.name", "Fixture")
    git(source, "config", "user.email", "test@example.invalid")
    (source / "legacy").touch()
    git(source, "add", ".")
    git(source, "commit", "-qm", "legacy layout")
    git(source, "checkout", "-qb", "dev")
    for name in (
        "app/main.py",
        "database/alembic.ini",
        "deploy/scripts/deploy_agent.sh",
        "deploy/scripts/check_agent_image.sh",
        "deploy/backend/config/environments/production.yaml",
        "deploy/backend/config/environments/staging.yaml",
        "deploy/backend/production/docker-compose.yml",
        "deploy/backend/staging/docker-compose.yml",
    ):
        path = source / name
        path.parent.mkdir(exist_ok=True, parents=True)
        if (ROOT / name).exists():
            shutil.copyfile(ROOT / name, path)
    git(source, "add", ".")
    git(source, "commit", "-qm", "agent layout")
    target = git(source, "rev-parse", "HEAD")
    repo = tmp_path / "host"
    git(tmp_path, "clone", "-q", "-b", "master", str(source), str(repo))
    legacy = repo / "deploy/compose/backend-host"
    legacy.mkdir(parents=True)
    (legacy / ".env").write_text("SAMPLE=1")
    (legacy / "data").mkdir()
    (legacy / "data/marker").touch()
    (legacy / "config/vault").mkdir(parents=True)
    (legacy / "config/vault/production.yaml").write_text("{}")
    (repo / "deploy/backend/staging").mkdir(parents=True)
    (repo / "deploy/backend/staging/.env").write_text("SAMPLE=1")
    (repo / "deploy/backend/config/vault").mkdir(parents=True)
    (repo / "deploy/backend/config/vault/staging.yaml").write_text("{}")
    docker = tmp_path / "docker"
    docker.write_text("""#!/bin/bash
set -eu
echo "$*" >> "$TRACE"
case " $* " in
    *' config --images '*)
        if [[ " $* " == *' -f - '* ]]; then cat >/dev/null; fi
        echo "fixture:$IMAGE_TAG" ;;
    *' image inspect '*RepoDigests*) echo "$DIGEST" ;;
    *' image inspect '*) echo "$IMAGE_REV" ;;
    *' run '*) exit "$CHECK_EXIT" ;;
    *' up '*)
        if [[ " $* " == *' -f - '* ]]; then cat >> "$TRACE"; fi
        exit "$UP_EXIT" ;;
esac
""")
    docker.chmod(0o700)
    return source, repo, target, legacy


def deploy(host, environment, **overrides):
    _, repo, target, _ = host
    step = yaml.safe_load((ROOT / ".github/workflows/deploy.yml").read_text())["jobs"]["deploy-backend"]["steps"][0]
    script = step["with"]["script"].replace("${{ inputs.environment }}", environment)
    trace = repo.parent / "trace"
    env = {
        "PATH": f"{repo.parent}:/usr/bin:/bin",
        "HOME": str(repo.parent),
        "DEPLOY_ROOT": str(repo),
        "IMAGE_TAG": "fixture",
        "IMAGE_REV": target,
        "DIGEST": "fixture@sha256:" + "a" * 64,
        "TRACE": str(trace),
        "CHECK_EXIT": "0",
        "UP_EXIT": "0",
        **overrides,
    }
    result = subprocess.run(["bash", "-c", script], cwd=repo, env=env, text=True, capture_output=True, timeout=15)
    return result, trace.read_text() if trace.exists() else ""


@pytest.mark.parametrize(
    "change",
    [
        "old_master",
        "missing_compose",
        "missing_config",
        "wrong_image",
        "wrong_layout",
        "missing_vault",
        "no_digest",
        "dirty",
    ],
)
def test_preflight_failure_preserves_checkout_and_local_files(host, change):
    source, repo, target, old = host
    before = git(repo, "rev-parse", "HEAD")
    if change == "missing_compose":
        compose = source / "deploy/backend/production/docker-compose.yml"
        compose.rename(source / "wrong.yml")
        git(source, "add", "-A")
        git(source, "commit", "-qm", "missing compose")
    if change == "missing_config":
        config = source / "deploy/backend/config/environments/production.yaml"
        config.rename(source / "wrong.yml")
        git(source, "add", "-A")
        git(source, "commit", "-qm", "missing environment")
        target = git(source, "rev-parse", "HEAD")
    if change == "dirty":
        (repo / "legacy").write_text("local changes")
    if change != "old_master":
        git(source, "branch", "-f", "master", "dev")
    if change == "missing_vault":
        (old / "config/vault/production.yaml").rename(old / "hidden")
    result, trace = deploy(
        host,
        "production",
        DIGEST="" if change == "no_digest" else "fixture@sha256:" + "a" * 64,
        IMAGE_REV="b" * 40 if change == "wrong_image" else target,
        CHECK_EXIT="1" if change == "wrong_layout" else "0",
    )
    assert result.returncode != 0
    assert git(repo, "rev-parse", "HEAD") == before
    assert (old / ".env").is_file() and (old / "data/marker").exists()
    assert " up " not in trace and "upgrade head" not in trace


@pytest.mark.parametrize("environment", ["production", "staging"])
def test_deploy_checks_image_before_migration_and_waits_for_health(host, environment):
    source, repo, target, old = host
    git(source, "branch", "-f", "master", "dev")
    result, trace = deploy(host, environment)
    assert result.returncode == 0, result.stderr
    assert git(repo, "rev-parse", "HEAD") == target
    assert trace.index("image inspect") < trace.index("run --rm") < trace.index(" up ") < trace.index("upgrade head")
    assert "--wait" in trace and "--pull never" in trace
    pinned = "fixture@sha256:" + "a" * 64
    assert f"/bin/sh {pinned} -ec" in trace
    assert f"image: {pinned}" in trace.split(" up ", 1)[1]
    assert "prune" not in trace
    if environment == "production":
        assert (repo / "deploy/backend/production/data/marker").exists()
    else:
        assert (old / "data/marker").exists()


def test_no_migration_after_failed_start(host):
    result, trace = deploy(host, "staging", UP_EXIT="1")
    assert result.returncode != 0
    assert "--wait" in trace and "upgrade head" not in trace


def test_build_records_producer_and_delta_does_not_inherit_old_revision():
    build = (ROOT / "deploy/scripts/build_push_backend_image.sh").read_text()
    assert "--build-arg AGENT_REVISION=" in build
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert "LABEL org.opencontainers.image.revision=" in dockerfile
    assert "ENV AGENT_REVISION=" in dockerfile
    delta = (ROOT / "deploy/scripts/offline_deploy.sh").read_text()
    assert 'ENV AGENT_REVISION=""' in delta
    assert 'LABEL org.opencontainers.image.revision=""' in delta
