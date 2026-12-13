"""DEPRECATED shim: import from ``evaluation.engine.pipeline.evidence_metrics_facade`` instead.

The module was relocated to ``evaluation.core`` in the 2026-06-18 framework
refactor so the layer-3 evaluator no longer needs to reach sideways into
the pipeline-runner package. This shim is removed in Phase 6.
"""
from __future__ import annotations

import warnings

from evaluation.engine.pipeline.evidence_metrics_facade import *  # noqa: F401,F403
from evaluation.engine.pipeline.evidence_metrics_facade import (  # noqa: F401
    CategoryCoverage,
    EvidenceMetrics,
    SourceGroundingMetrics,
    TrackMetrics,
    query_evidence_metrics,
)


warnings.warn(
    "evaluation.engine.pipeline.evidence_metrics is deprecated; "
    "import from evaluation.engine.pipeline.evidence_metrics_facade instead.",
    DeprecationWarning,
    stacklevel=2,
)
