"""DEPRECATED package surface.

The flat ``evaluation.framework.layer3.*`` layout was reorganized in the 2026-06-18
framework refactor (see
``docs/active/2026-06-18-benchmark-framework-refactor-plan.md``). Every
old dotted path is preserved here via lazy ``__getattr__`` for one
release. Removed in Phase 6.
"""
from __future__ import annotations

import importlib
import warnings

_REDIRECT: dict[str, str] = {
    "select_entries": "evaluation.engine.datasets.clingen.select_entries",
    "fetch_literature": "evaluation.engine.datasets.clingen.fetch_literature",
    "download_pdfs": "evaluation.engine.datasets.clingen.download_pdfs",
    "generate_ground_truth": "evaluation.engine.datasets.clingen.generate_ground_truth",
    "generate_rett_ground_truth": "evaluation.engine.datasets.clingen.generate_rett_ground_truth",
    "visualize": "evaluation.engine.datasets.clingen.visualize",
    "preprocess": "evaluation.engine.runners.clingen_preprocess",
}


def __getattr__(name: str):  # noqa: D401
    target = _REDIRECT.get(name)
    if target is None:
        raise AttributeError(f"module 'evaluation.framework.layer3' has no attribute {name!r}")
    warnings.warn(
        f"evaluation.framework.layer3.{name} is deprecated; import from {target} instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    module = importlib.import_module(target)
    globals()[name] = module
    return module


def __dir__() -> list[str]:
    return sorted(set(globals()) | _REDIRECT.keys())
