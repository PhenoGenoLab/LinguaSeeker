"""DEPRECATED package: import from ``evaluation.framework.analysis.<group>`` instead.

The legacy flat ``evaluation.framework.layer3.analysis`` package was reorganized
into thematic subgroups under ``evaluation.framework.analysis`` during the
2026-06-18 framework refactor. This module remains as a compatibility
shim and is removed in Phase 6.

Lazy ``__getattr__`` keeps every old dotted path
(e.g. ``evaluation.framework.layer3.analysis.reconcile_ablation``) importable
without paying for 32 modules at import time.
"""
from __future__ import annotations

import importlib
import warnings

# old submodule name -> new dotted path
_REDIRECT: dict[str, str] = {
    "reconcile_ablation": "evaluation.framework.analysis.reconcile.ablation",
    "reconcile_case_studies": "evaluation.framework.analysis.reconcile.case_studies",
    "reconcile_oracle_upper_bound": "evaluation.framework.analysis.reconcile.oracle_upper_bound",
    "contextual_reconcile_diagnosis": "evaluation.framework.analysis.reconcile.contextual_diagnosis",
    "traceability_metrics": "evaluation.framework.analysis.traceability.metrics",
    "arbitrator_dataset": "evaluation.engine.analysis.arbitrator.dataset",
    "arbitrator_policy_eval": "evaluation.engine.analysis.arbitrator.policy_eval",
    "select_benchmark_b_pilot": "evaluation.engine.analysis.pilot_selection",
    "benchmark_b_phase2_queue": "evaluation.engine.analysis.phase2_queue",
    "benchmark_b_phase2_runtime_metrics": "evaluation.framework.analysis.benchmark_b.phase2_runtime_metrics",
    "benchmark_readiness": "evaluation.framework.analysis.dataset_curation.readiness",
    "source_inventory": "evaluation.framework.analysis.dataset_curation.source_inventory",
    "select_expansion_entries": "evaluation.framework.analysis.dataset_curation.select_expansion",
    "expansion_artifact_coverage": "evaluation.framework.analysis.dataset_curation.expansion_artifact_coverage",
    "alignment_annotation_protocol": "evaluation.framework.analysis.dataset_curation.alignment_annotation_protocol",
    "generate_alignment_annotations": "evaluation.framework.analysis.dataset_curation.generate_alignment_annotations",
    "alignment_metrics": "evaluation.framework.analysis.dataset_curation.alignment_metrics",
    "evidence_augmentation_metrics": "evaluation.framework.analysis.dataset_curation.evidence_augmentation_metrics",
    "leakage_check": "evaluation.framework.analysis.dataset_curation.leakage_check",
    "inventory_system_runs": "evaluation.framework.analysis.dataset_curation.inventory_system_runs",
    "phase2_artifact_coverage": "evaluation.framework.analysis.dataset_curation.phase2_artifact_coverage",
    "materialize_phase2_artifacts": "evaluation.framework.analysis.dataset_curation.materialize_phase2_artifacts",
    "report_from_system_runs": "evaluation.framework.analysis.dataset_curation.report_from_system_runs",
    "g1_decision": "evaluation.framework.analysis.paper_artifacts.g1_decision",
    "g2_statistics": "evaluation.framework.analysis.paper_artifacts.g2_statistics",
    "main_paper_tables": "evaluation.framework.analysis.paper_artifacts.main_paper_tables",
    "main_paper_rescue_manifest": "evaluation.framework.analysis.paper_artifacts.main_paper_rescue_manifest",
    "prompt_model_baseline_tables": "evaluation.framework.analysis.baselines.prompt_model_baseline_tables",
    "diagnose_baselines": "evaluation.framework.analysis.diagnostics.baselines",
    "diagnose_block_recall": "evaluation.framework.analysis.diagnostics.block_recall",
    "diagnose_extraction": "evaluation.framework.analysis.diagnostics.extraction",
    "diagnose_reconcile_errors": "evaluation.framework.analysis.diagnostics.reconcile_errors",
    # runners (moved out in Phase 3)
    "run_phase2_artifact_batch": "evaluation.engine.runners.phase2_batch",
    "benchmark_b_phase2_sample_runner": "evaluation.engine.runners.benchmark_b_phase2_sample",
}


def __getattr__(name: str):  # noqa: D401 - module-level lazy attr
    """Resolve ``evaluation.framework.layer3.analysis.<name>`` to its new location."""
    target = _REDIRECT.get(name)
    if target is None:
        raise AttributeError(
            f"module 'evaluation.framework.layer3.analysis' has no attribute {name!r}"
        )
    warnings.warn(
        f"evaluation.framework.layer3.analysis.{name} is deprecated; "
        f"import from {target} instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    module = importlib.import_module(target)
    globals()[name] = module
    return module


def __dir__() -> list[str]:
    return sorted(set(globals()) | _REDIRECT.keys())
