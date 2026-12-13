"""DEPRECATED package: HTTP pipeline benchmark moved to ``evaluation.engine.runners``.

* ``evaluation.engine.pipeline.benchmark`` -> ``evaluation.engine.runners.pipeline_e2e``
* ``evaluation.engine.pipeline.evidence_metrics`` -> ``evaluation.engine.pipeline.evidence_metrics_facade``

Removed in Phase 6 of the 2026-06-18 framework refactor.
"""
from __future__ import annotations

import importlib
import warnings

_REDIRECT: dict[str, str] = {
    "benchmark": "evaluation.engine.runners.pipeline_e2e",
    "evidence_metrics": "evaluation.engine.pipeline.evidence_metrics_facade",
}


def __getattr__(name: str):  # noqa: D401
    target = _REDIRECT.get(name)
    if target is None:
        raise AttributeError(f"module 'evaluation.engine.pipeline' has no attribute {name!r}")
    warnings.warn(
        f"evaluation.engine.pipeline.{name} is deprecated; import from {target} instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    module = importlib.import_module(target)
    globals()[name] = module
    return module


def __dir__() -> list[str]:
    return sorted(set(globals()) | _REDIRECT.keys())
