"""Verify skill: one AgentScope agent checks candidate facts against the source window."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from src.pipeline.skills.extraction.prompts import VERIFY_PROMPT
from src.pipeline.runtime.skill_card import skill_dir as _skill_dir
from src.pipeline.runtime.structured_skill import StructuredStageSkill


class Verdict(BaseModel):
    """One verification label. The schema is the agent's structured output."""

    model_config = ConfigDict(extra="forbid")

    fact_id: str
    label: str
    reason: str


class VerifyReply(BaseModel):
    """Structured reply the verify agent must produce."""

    model_config = ConfigDict(extra="forbid")

    verdicts: list[Verdict]


class VerifySkill(StructuredStageSkill):
    """Bounded verify skill. Reasoning tier; it must not rewrite the fact."""

    name = "fact_chain_verify"
    stage = "verify"
    reply_schema = VerifyReply
    system_prompt = VERIFY_PROMPT
    default_tier = "reasoning"
    skill_directory = str(_skill_dir(__file__, "verify_skill"))


__all__ = ["Verdict", "VerifyReply", "VerifySkill"]
