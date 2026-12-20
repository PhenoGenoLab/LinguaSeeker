"""Replay the launcher's exact supervision functions with owned local processes."""

import os
from pathlib import Path
import signal
import subprocess
import sys

import pytest


@pytest.mark.parametrize("status", [0, 7])
def test_owned_uv_parent_forwards_shutdown_without_signalling_other_processes(tmp_path, status):
    script = Path(__file__).resolve().parents[2] / "scripts/pipeline/run_filtered_batch.sh"
    source = script.read_text()
    supervision = (
        "backend_running() {" + source.split("backend_running() {", 1)[1].split('\necho "  Backend started', 1)[0]
    )
    child = tmp_path / "child.py"
    child.write_text(
        "import os, signal, sys, time\n"
        "from pathlib import Path\n"
        "root = Path(sys.argv[1])\n"
        "def stop(*args):\n"
        "    (root / 'stopped').write_text(str(os.getpid()))\n"
        "    raise SystemExit(0)\n"
        "signal.signal(signal.SIGTERM, stop)\n"
        "(root / 'ready').write_text(str(os.getpid()))\n"
        "while True: time.sleep(0.1)\n"
    )
    controller = tmp_path / "controller.sh"
    controller.write_text(
        "set -euo pipefail\nroot=$1\nstatus=$2\n"
        'nohup uv run --no-project python "$root/child.py" "$root" >"$root/child.log" 2>&1 &\n'
        "BACKEND_PID=$!\n" + supervision + "\n"
        "for attempt in $(seq 1 200); do\n"
        '  if [[ -f $root/ready ]]; then exit "$status"; fi\n'
        "  backend_running || exit 99\n"
        "  sleep 0.05\n"
        "done\nexit 98\n"
    )
    outsider = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
    process = None
    try:
        process = subprocess.Popen(
            ["bash", str(controller), str(tmp_path), str(status)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        stdout, stderr = process.communicate(timeout=25)
        assert process.returncode == status, stdout + stderr + (tmp_path / "child.log").read_text()
        ready = (tmp_path / "ready").read_text()
        assert (tmp_path / "stopped").is_file()
        assert (tmp_path / "stopped").read_text() == ready
        with pytest.raises(ProcessLookupError):
            os.kill(int(ready), 0)
        assert outsider.poll() is None
    finally:
        if process is not None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            process.communicate(timeout=10)
        outsider.terminate()
        outsider.wait(timeout=10)
