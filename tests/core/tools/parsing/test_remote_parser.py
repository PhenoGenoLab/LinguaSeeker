"""Tests for remote parser module."""

from __future__ import annotations

import asyncio
import os
from unittest.mock import patch

import pytest

from src.core.tools.parsing.contracts import MinerULocalBatchOptions
from src.core.tools.parsing.remote.direct import mineru_direct
from src.core.tools.parsing.remote.parser import MinerURemoteParser


def test_mineru_remote_parser_name():
    """Test parser name property."""
    parser = MinerURemoteParser(api_token="test-token")
    assert parser.name == "mineru-remote"


def test_mineru_remote_parser_initialization():
    """Test parser initialization with config."""
    parser = MinerURemoteParser(
        api_token="test-token",
        poll_interval=3.0,
        max_poll_attempts=100,
    )
    assert parser._api_token == "test-token"
    assert parser._poll_interval == 3.0
    assert parser._max_poll_attempts == 100


def test_mineru_remote_parser_default_values():
    """Test parser default values."""
    parser = MinerURemoteParser(api_token="test-token")
    assert parser._poll_interval == 2.0
    assert parser._max_poll_attempts == 150


def test_mineru_direct_strips_proxy_env_and_restores(monkeypatch):
    """MinerU calls must never see process proxy variables."""
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("ALL_PROXY", "socks5://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "localhost")

    async def scenario() -> tuple[dict[str, str], dict[str, str]]:
        async with mineru_direct():
            inside = {k: os.environ[k] for k in ("HTTPS_PROXY", "ALL_PROXY", "NO_PROXY") if k in os.environ}
        after = {k: os.environ[k] for k in ("HTTPS_PROXY", "ALL_PROXY", "NO_PROXY") if k in os.environ}
        return inside, after

    inside, after = asyncio.run(scenario())

    assert "HTTPS_PROXY" not in inside
    assert "ALL_PROXY" not in inside
    assert inside["NO_PROXY"] == "*"
    assert after == {"HTTPS_PROXY": "http://127.0.0.1:9", "ALL_PROXY": "socks5://127.0.0.1:9", "NO_PROXY": "localhost"}


@pytest.mark.asyncio
async def test_upload_runs_without_process_proxy(monkeypatch):
    """Regression: a machine-wide proxy must not reach the MinerU upload call."""
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    parser = MinerURemoteParser(api_token="test-token")
    seen: dict[str, object] = {}

    async def fake_upload(**kwargs):
        seen["https_proxy"] = os.environ.get("HTTPS_PROXY")
        seen["no_proxy"] = os.environ.get("NO_PROXY")
        return {"code": 0, "msg": "ok", "data": {"batch_id": "b-1", "file_urls": ["u"]}}

    with patch("rust_io.net.mineru_upload_local_files", side_effect=fake_upload):
        await parser.upload_local_files([__file__], options=MinerULocalBatchOptions())

    assert seen["https_proxy"] is None
    assert seen["no_proxy"] == "*"
    assert os.environ["HTTPS_PROXY"] == "http://127.0.0.1:9"
