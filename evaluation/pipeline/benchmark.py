"""DEPRECATED shim: use ``evaluation.runners.pipeline_e2e``."""
from __future__ import annotations

import warnings

from evaluation.runners.pipeline_e2e import *  # noqa: F401,F403


warnings.warn(
    "evaluation.pipeline.benchmark is deprecated; use evaluation.runners.pipeline_e2e instead.",
    DeprecationWarning,
    stacklevel=2,
)
