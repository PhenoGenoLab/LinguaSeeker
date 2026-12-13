"""evaluation.config — centralized configuration home for the benchmark suite.

Two complementary mechanisms live here:

* **Static file configs** (``files/``): plain files copied into their consumer
  locations (``rett_config*.json``, the Rett annotation ``config.yaml`` /
  ``.env``). Copy commands live in ``benchmark/config/README.md``.

* **Runtime code defaults** (``defaults.py``) is the single source of truth for
  benchmark operational constants previously duplicated across runners
  (pipeline base URL, Phase 2 status sets, filter thresholds, default I/O
  dirs, Rett seed queries, the canonical rett_config path). Import from
  ``evaluation.engine.defaults``.

Pipeline poll/retry constants (``POLL_INTERVAL_S`` / ``MAX_POLL_ATTEMPTS`` /
``TERMINAL_STATUSES``) remain canonical in ``evaluation.engine.core.pipeline_client``
because they are tied to the ``submit_and_poll`` primitive and its test
monkeypatch contract; runners import them from ``evaluation.core``.
"""
