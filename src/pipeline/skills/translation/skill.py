"""Translate skill: one AgentScope agent renders presentation fields in English."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from src.pipeline.runtime.skill_card import skill_dir as _skill_dir
from src.pipeline.runtime.structured_skill import StructuredStageSkill
from src.pipeline.skills.translation.prompts import TRANSLATE_PROMPT


class TranslationItem(BaseModel):
    """One presentation-field translation. Not a new fact."""

    model_config = ConfigDict(extra="forbid")

    fact_id: str
    english_text: str


class TranslateReply(BaseModel):
    """Structured reply the translate agent must produce."""

    model_config = ConfigDict(extra="forbid")

    translations: list[TranslationItem]


class TranslateSkill(StructuredStageSkill):
    """Bounded translate skill. Fast tier; preserved fields never reach it."""

    name = "fact_chain_translate"
    stage = "translate"
    reply_schema = TranslateReply
    system_prompt = TRANSLATE_PROMPT
    default_tier = "fast"
    skill_directory = str(_skill_dir(__file__, "translate_skill"))


__all__ = ["TranslateReply", "TranslateSkill", "TranslationItem"]
