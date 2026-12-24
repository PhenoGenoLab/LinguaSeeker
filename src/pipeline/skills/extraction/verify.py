"""Verify skill: one AgentScope agent checks candidate facts against the source window."""

from __future__ import annotations

from src.core.shared.tools.fact_chain.contracts import Verdict, VerifyReply
from src.pipeline.skills.extraction.prompts import VERIFY_PROMPT
from src.pipeline.runtime.skill_card import skill_dir as _skill_dir
from src.pipeline.runtime.structured_skill import StructuredStageSkill


class VerifySkill(StructuredStageSkill):
    """Bounded verify skill. Reasoning tier; it must not rewrite the fact."""

    name = "fact_chain_verify"
    stage = "verify"
    reply_schema = VerifyReply
    system_prompt = VERIFY_PROMPT
    default_tier = "reasoning"
    skill_directory = str(_skill_dir(__file__, "verify_skill"))


__all__ = ["Verdict", "VerifyReply", "VerifySkill"]
