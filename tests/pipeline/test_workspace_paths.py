"""Repository-local paths must stay inside the standalone Agent checkout."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_config_logs_and_images_are_local_to_agent() -> None:
    from src.api.v1 import annotations
    from src.core.config import CONFIG_ROOT
    from src.utils.logger import LOG_DIR
    from src.pipeline.graph.phases import fact_chain, parsing

    assert (ROOT / "app/main.py").is_file()
    assert CONFIG_ROOT == ROOT / "deploy/backend"
    assert (CONFIG_ROOT / "config/defaults/main.yaml").is_file()
    assert LOG_DIR == ROOT / "logs"
    assert parsing.PIPELINE_DATA_ROOT == fact_chain.PIPELINE_DATA_ROOT == ROOT / "data/pipeline"
    assert annotations._PROJECT_ROOT == ROOT


def test_seed_and_terminology_paths_are_local_to_agent() -> None:
    from src.core.tools.standardization.context_pack.core import _MONDO_DIR
    from src.dao.postgresql.standardization.runner import ONTOLOGY_SEED_DIR
    from src.pipeline.skills.extraction.service import HGNC_SEED_PATH

    assert ONTOLOGY_SEED_DIR == ROOT / "database/seeds"
    assert HGNC_SEED_PATH == ONTOLOGY_SEED_DIR / "hgnc_complete_set.tsv"
    assert _MONDO_DIR == ROOT / "database/terminology_database/mondo"
