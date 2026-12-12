"""DEPRECATED shim: import from ``evaluation.core.mondo_hierarchy`` instead.

Relocated in the 2026-06-18 framework refactor. Removed in Phase 6.
"""
from __future__ import annotations

import warnings

from evaluation.core.mondo_hierarchy import *  # noqa: F401,F403
from evaluation.core.mondo_hierarchy import MondoHierarchy  # noqa: F401


warnings.warn(
    "evaluation.layer3.mondo_hierarchy is deprecated; "
    "import from evaluation.core.mondo_hierarchy instead.",
    DeprecationWarning,
    stacklevel=2,
)
