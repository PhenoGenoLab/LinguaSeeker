"""DEPRECATED shim: use ``evaluation.engine.runners.pipeline_e2e``."""
from __future__ import annotations

import warnings

from evaluation.engine.runners.pipeline_e2e import *  # noqa: F401,F403


warnings.warn(
    "evaluation.engine.pipeline.benchmark is deprecated; use evaluation.engine.runners.pipeline_e2e instead.",
    DeprecationWarning,
    stacklevel=2,
)
