"""Evaluation system: framework (semantics) + engine (execution).

Layers:
- ``evaluation.framework`` — pure semantic definitions: contracts, matching,
  aggregation, field/HGVS normalization, MONDO hierarchy, layer-3 rules,
  analysis methodology. MUST NOT import from ``evaluation.engine``.
- ``evaluation.engine`` — execution: pipeline drivers, dataset builders,
  literature acquisition, scripts, infra glue (paths/pdf/pipeline_client).
  MAY import from ``evaluation.framework``.
- ``benchmark/`` — data assets only (PDFs, annotations, staging frames).
"""
