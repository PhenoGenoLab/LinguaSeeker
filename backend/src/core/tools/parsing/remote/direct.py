"""Direct-only networking for MinerU cloud calls.

``mineru.net`` and its object storage (``mineru.oss-cn-shanghai.aliyuncs.com``)
are mainland-China endpoints. The bundled ``rust_io.net`` MinerU bindings read
``ALL_PROXY``/``HTTPS_PROXY``/``HTTP_PROXY`` from the process environment on
every call and ignore ``NO_PROXY``, so a machine-wide proxy sends uploads,
polling and result downloads to the wrong route.

Every MinerU call therefore runs inside :func:`mineru_direct`, which removes the
proxy variables and sets ``NO_PROXY=*`` for the duration of that single request
and restores the previous values afterwards. The scope is one HTTP round trip
and serialized per event loop, so it cannot interleave with another MinerU call;
other outbound clients keep their own routing for the rest of the time.
"""

from __future__ import annotations

import asyncio
import os
import weakref
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

_PROXY_VARS = ("ALL_PROXY", "all_proxy", "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy")
_NO_PROXY_VARS = ("NO_PROXY", "no_proxy")

_LOCKS: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def _lock() -> asyncio.Lock:
    """Return the guard lock bound to the running event loop."""
    loop = asyncio.get_running_loop()
    lock = _LOCKS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _LOCKS[loop] = lock
    return lock


def _enter() -> dict[str, str | None]:
    saved = {name: os.environ.get(name) for name in (*_PROXY_VARS, *_NO_PROXY_VARS)}
    for name in _PROXY_VARS:
        os.environ.pop(name, None)
    for name in _NO_PROXY_VARS:
        os.environ[name] = "*"
    return saved


def _exit(saved: dict[str, str | None]) -> None:
    for name, value in saved.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


@asynccontextmanager
async def mineru_direct() -> AsyncIterator[None]:
    """Run one MinerU network call with proxy environment variables removed."""
    async with _lock():
        saved = _enter()
        try:
            yield
        finally:
            _exit(saved)
