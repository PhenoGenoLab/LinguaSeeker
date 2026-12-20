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
