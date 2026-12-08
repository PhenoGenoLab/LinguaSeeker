"""Prompt identities for the source fact chain.

The prompt text itself lives in the skill cards next to each agent
(``extract_skill/SKILL.md``, ``verify_skill/SKILL.md``, and the translation
skill). This module only reads those cards and derives the version hashes a
persisted chain run must match to stay reusable.
"""

from __future__ import annotations

from src.core.shared.tools.fact_chain.contracts import (
    FIELD_MODES,
    PromptVersions,
    sha256_text,
)
from src.pipeline.runtime.skill_card import instruction, skill_dir
from src.pipeline.skills.translation.prompts import TRANSLATE_PROMPT_VERSION


EXTRACT_PROMPT = instruction(skill_dir(__file__, "..", "extract_skill"))
VERIFY_PROMPT = instruction(skill_dir(__file__, "..", "verify_skill"))
EXTRACT_PROMPT_VERSION = "extract:" + sha256_text(EXTRACT_PROMPT)[:12]
VERIFY_PROMPT_VERSION = "verify:" + sha256_text(VERIFY_PROMPT)[:12]
PRESENTATION_VERSION = "en-presentation-v1:" + TRANSLATE_PROMPT_VERSION


def current_prompt_versions(presentation_version: str = PRESENTATION_VERSION) -> PromptVersions:
    """Return the prompt identities a run must match to be reusable."""
    return PromptVersions(
        extract=EXTRACT_PROMPT_VERSION,
        verify=VERIFY_PROMPT_VERSION,
        translate=TRANSLATE_PROMPT_VERSION,
        presentation=presentation_version,
    )


PRESENTED_FIELD_IDS: tuple[str, ...] = tuple(field_id for field_id, mode in FIELD_MODES.items() if mode == "presented")

__all__ = [
    "EXTRACT_PROMPT",
    "EXTRACT_PROMPT_VERSION",
    "PRESENTATION_VERSION",
    "PRESENTED_FIELD_IDS",
    "VERIFY_PROMPT",
    "VERIFY_PROMPT_VERSION",
    "current_prompt_versions",
]
