"""Agent paths shared by runtime layers without loading configuration."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PIPELINE_DATA_ROOT = REPO_ROOT / "data" / "pipeline"
