"""Translate-stage prompt: presentation fields only, never new facts.

The stage translates the *presentation* fields of already-verified facts; it may
not introduce facts, alter polarity or touch preserved fields.
"""

from __future__ import annotations

from src.core.shared.tools.fact_chain.contracts import sha256_text
from src.pipeline.runtime.skill_card import instruction, skill_dir


TRANSLATE_PROMPT = instruction(skill_dir(__file__, "translate_skill"))
TRANSLATE_PROMPT_VERSION = "translate:" + sha256_text(TRANSLATE_PROMPT)[:12]


__all__ = ["TRANSLATE_PROMPT", "TRANSLATE_PROMPT_VERSION"]
