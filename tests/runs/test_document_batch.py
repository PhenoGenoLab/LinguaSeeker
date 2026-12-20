"""Synthetic, offline batch-state and process ownership regressions."""

from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest

from scripts.pipeline import run_document_batch as batch


class Client:
    """A queue that completes one document per submission."""

    def __init__(self):
        self.calls = 0
        self.polls = 0

    async def post(self, url, json, **kwargs):
        self.calls += 1
        run = str(self.calls)
        self.reply = {
            "processing_run_id": run,
            "source_document_id": "document",
            "status": "queued",
            "status_url": f"/api/v1/pipeline/runs/{run}/status",
        }
        return SimpleNamespace(status_code=202, raise_for_status=lambda: None, json=lambda: self.reply)

    async def get(self, url, **kwargs):
        self.polls += 1
        assert url.endswith(self.reply["status_url"])
        return SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {**self.reply, "pipeline_status": "completed"},
        )


@pytest.mark.parametrize("run,document", [(None, "document"), ("../run", "document"), ("run", ""), ("run", "../doc")])
def test_submission_rejects_missing_or_path_like_identifiers(run, document):
    with pytest.raises(ValueError, match="Invalid submission identity"):
        batch.SubmitResult(run, document, "queued", f"/api/v1/pipeline/runs/{run}/status")


@pytest.fixture
def config(tmp_path, monkeypatch):
    folder = tmp_path / "first"
    folder.mkdir()
    (folder / "same.pdf").write_bytes(b"%PDF-test")
    state = tmp_path / "state.jsonl"
    monkeypatch.setattr(sys, "argv", ["batch", "--input-dir", str(folder), "--state", str(state)])
    monkeypatch.setenv("API_KEY", uuid4().hex)
    return replace(batch.parse_args(), poll_interval=0.0)


async def process(client, config, targets=None):
    job = batch.discover_documents(config.input_dir, config.extensions, None)[0]
    return await batch.process_document(
        client, config, batch.StateStore(config.state_path), batch.SubmitThrottle(0), targets or {}, job
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["bytes", "folder", "target", "endpoint", "mode", "model", "review", "profile"])
async def test_state_binds_content_batch_and_configuration(config, change, monkeypatch):
    client = Client()
    assert await process(client, config) == "completed"
    assert await process(client, config) == "completed"
    assert client.calls == 1
    targets = {}
    if change == "bytes":
        (config.input_dir / "same.pdf").write_bytes(b"%PDF-next")
    elif change == "folder":
        folder = config.input_dir.parent / "second"
        folder.mkdir()
        (folder / "same.pdf").write_bytes(b"%PDF-test")
        config = replace(config, input_dir=folder)
    elif change == "target":
        targets = {"same.pdf": {"gene_symbol": "EXAMPLE", "disease_name": "fixture"}}
    elif change == "endpoint":
        config = replace(config, base_url="http://127.0.0.1:8010")
    elif change == "model":
        monkeypatch.setenv("FAST_LLM_MODEL", "another")
    elif change == "review":
        config = replace(config, review_reject_policy="another")
    elif change == "profile":
        config = replace(config, extraction_profile="another")
    else:
        config = replace(config, extraction_mode="another")
    assert await process(client, config, targets) == "completed"
    assert client.calls == 2
    assert await process(client, config, targets) == "completed"
    assert client.calls == 2
    events = config.state_path.read_text()
    assert config.api_key not in events
    assert str(config.input_dir) not in events


@pytest.mark.asyncio
async def test_legacy_success_is_not_a_resume_key_and_pending_work_is_resumed(config):
    client = Client()
    config.state_path.write_text('{"document":"same.pdf","status":"completed"}\n')
    assert await process(client, config) == "completed"
    assert client.calls == 1
    records = config.state_path.read_text().splitlines()
    assert json.loads(records[-2])["status"] == "queued"
    config.state_path.write_text("\n".join(records[:-1]) + "\n")
    assert await process(client, config) == "completed"
    assert client.polls == 2 and client.calls == 1


@pytest.mark.asyncio
async def test_corrupt_tail_does_not_hide_the_first_new_record(config):
    client = Client()
    config.state_path.write_text('{"document":"truncated')
    assert await process(client, config) == "completed"
    lines = config.state_path.read_text().splitlines()
    assert json.loads(lines[-2])["status"] == "queued"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "malformed",
    [
        {"document": ["same.pdf"], "request_sha256": ""},
        {"document": "same.pdf", "request_sha256": ["invalid"]},
    ],
)
async def test_malformed_state_identity_does_not_hide_a_valid_completed_record(config, malformed):
    client = Client()
    assert await process(client, config) == "completed"
    prior = json.dumps(malformed).encode() + b"\n" + config.state_path.read_bytes()
    config.state_path.write_bytes(prior)
    assert await process(client, config) == "completed"
    assert client.calls == 1 and config.state_path.read_bytes() == prior


@pytest.mark.asyncio
async def test_running_batch_holds_exclusive_state_lock(config, monkeypatch):
    import fcntl

    config.state_path.touch()
    with config.state_path.open("a") as holder:
        fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        monkeypatch.setattr(batch.httpx, "AsyncClient", lambda **kwargs: pytest.fail("competing batch started"))
        with pytest.raises(BlockingIOError):
            await batch.run_batch(config)


def test_filtered_preview_needs_no_server_or_vault(tmp_path):
    root = Path(__file__).resolve().parents[2]
    script = root / "scripts/pipeline/run_filtered_batch.sh"
    fixture = tmp_path / "scripts/pipeline"
    fixture.mkdir(parents=True)
    (tmp_path / "demo.pdf").write_bytes(b"%PDF")
    (fixture / script.name).write_bytes(script.read_bytes())
    result = subprocess.run(
        ["bash", str(fixture / script.name), "--dry-run"],
        env={"PATH": "/usr/bin:/bin", "INPUT_DIR": str(tmp_path)},
        text=True,
        capture_output=True,
        timeout=5,
    )
    assert result.returncode == 0, result.stderr
    assert "demo.pdf" in result.stdout
    assert not (tmp_path / "data").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("mismatch", ["url", "processing_run_id", "source_document_id", "missing_id"])
async def test_mismatched_status_cannot_mark_this_request_completed(config, mismatch):
    class OtherRun(Client):
        async def post(self, url, json, **kwargs):
            response = await super().post(url, json, **kwargs)
            if mismatch == "url":
                self.reply["status_url"] = "/api/v1/pipeline/runs/other/status"
            return response

        async def get(self, url, **kwargs):
            response = await super().get(url, **kwargs)
            data = response.json()
            if mismatch == "missing_id":
                del data["source_document_id"]
            else:
                data[mismatch] = "different"
            response.json = lambda: data
            return response

    bad = OtherRun()
    with pytest.raises(ValueError, match="identity"):
        await process(bad, config)
    if mismatch == "url":
        assert bad.polls == 0
    if config.state_path.exists():
        assert all(json.loads(row)["status"] != "completed" for row in config.state_path.read_text().splitlines())


@pytest.mark.asyncio
async def test_batch_preserves_markdown_bytes_and_waits_for_queued_document(config, monkeypatch):
    class Queue(Client):
        async def post(self, url, json, **kwargs):
            assert json["pre_parsed_markdown"] == "demo\r\n"
            return await super().post(url, json, **kwargs)

        async def get(self, url, **kwargs):
            response = await super().get(url, **kwargs)
            if self.polls == 1:
                response.json = lambda: {**self.reply, "source_document_id": "", "pipeline_status": "queued"}
            return response

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

    client = Queue()
    monkeypatch.setattr(batch.httpx, "AsyncClient", lambda **kwargs: client)
    (config.input_dir / "demo.md").write_bytes(b"demo\r\n")
    config.state_path.write_text("[]\n")
    await batch.run_batch(replace(config, extensions=(".md",)))
    assert client.polls == 2 and client.calls == 1
    assert json.loads(config.state_path.read_text().splitlines()[-1])["status"] == "completed"


@pytest.mark.asyncio
async def test_cache_hit_remains_pending_until_ownership_is_confirmed(config):
    class Cached(Client):
        async def post(self, url, json, **kwargs):
            response = await super().post(url, json, **kwargs)
            self.reply["status"] = "cached"
            return response

        async def get(self, url, **kwargs):
            response = await super().get(url, **kwargs)
            response.json = lambda: {**self.reply, "source_document_id": "other", "pipeline_status": "completed"}
            return response

    with pytest.raises(ValueError, match="identity"):
        await process(Cached(), config)
    assert json.loads(config.state_path.read_text())["status"] == "queued"
