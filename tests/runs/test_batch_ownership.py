"""Regression tests for local data and helper process ownership."""

from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def test_public_tree_excludes_runtime_and_evaluation_artifacts():
    files = subprocess.check_output(
        ["git", "ls-files", "--", "data/*", ":!data/README.md", "benchmark/**", "gold_samples/**", "*.pid"],
        cwd=ROOT,
    )
    assert not files, "untrack runtime or evaluation data before publication"


def test_filtered_launcher_does_not_use_shared_pid_or_pass_credentials_as_arguments():
    script = (ROOT / "scripts/pipeline/run_filtered_batch.sh").read_text()
    assert "batch_backend.pid" not in script
    assert "--api-key " not in script
    assert "--host 127.0.0.1" in script


def test_existing_batch_lock_stops_before_accessing_a_vault_or_starting_a_server(tmp_path):
    import fcntl

    script = ROOT / "scripts/pipeline/run_filtered_batch.sh"
    folder = tmp_path / "scripts/pipeline"
    folder.mkdir(parents=True)
    (folder / script.name).write_bytes(script.read_bytes())
    (tmp_path / "demo.pdf").write_bytes(b"%PDF")
    (tmp_path / "data").mkdir()
    with (tmp_path / "data/filtered_batch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run(
            ["bash", str(folder / script.name)],
            env={"PATH": "/usr/bin:/bin", "INPUT_DIR": str(tmp_path)},
            text=True,
            capture_output=True,
            timeout=5,
        )
    assert result.returncode != 0
    assert "already running" in result.stderr
    assert not (tmp_path / "logs").exists()


def test_test_session_never_deletes_existing_agent_artifacts(tmp_path):
    import os
    import sys

    marker = tmp_path / "data/pipeline/previous/fact_chain/doc/extraction_result.json"
    marker.parent.mkdir(parents=True)
    marker.write_text("preserved")
    (tmp_path / "conftest.py").write_bytes((ROOT / "tests/conftest.py").read_bytes())
    (tmp_path / "test_fixture.py").write_text("def test_fixture(): assert 2 + 2 == 4\n")
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "test_fixture.py"],
        cwd=tmp_path,
        env=dict(os.environ, PYTHONPATH=os.pathsep.join((str(ROOT), os.environ.get("PYTHONPATH", "")))),
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert marker.read_text() == "preserved"
