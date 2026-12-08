"""Every stage skill is an AgentScope skill directory with a loadable SKILL.md."""

from __future__ import annotations

import pytest

from src.core.shared.tools.fact_chain.contracts import ALLOWED_FIELD_IDS
from src.pipeline.runtime.skill_card import load_skill, skill_dir, skill_root
from src.pipeline.skills.extraction.prompts import EXTRACT_PROMPT, VERIFY_PROMPT
from src.pipeline.skills.translation.prompts import TRANSLATE_PROMPT


STAGE_SKILL_DIRS = {
    "acquisition": "src/pipeline/skills/acquisition",
    "parsing": "src/pipeline/skills/parsing",
    "standardization": "src/pipeline/skills/standardization",
}

FACT_CHAIN_SKILL_DIRS = {
    "fact-chain-extract": str(skill_dir("src/pipeline/skills/extraction/extract_skill/SKILL.md")),
    "fact-chain-verify": str(skill_dir("src/pipeline/skills/extraction/verify_skill/SKILL.md")),
    "fact-chain-translate": str(skill_dir("src/pipeline/skills/translation/translate_skill/SKILL.md")),
}


def _dirs() -> dict[str, str]:
    merged = {name: str(directory) for name, directory in STAGE_SKILL_DIRS.items()}
    merged.update(FACT_CHAIN_SKILL_DIRS)
    return merged


def test_every_stage_skill_card_loads_with_a_unique_name_and_instructions() -> None:
    names = []
    for directory in _dirs().values():
        card = load_skill(directory)
        assert str(card["name"]).strip(), f"{directory} has no name"
        assert str(card["description"]).strip(), f"{directory} has no description"
        assert card.content.strip(), f"{directory} has no instructions"
        names.append(str(card["name"]))

    assert sorted(names) == sorted(
        ["acquisition", "parsing", "standardization", "fact-chain-extract", "fact-chain-verify", "fact-chain-translate"]
    )


def test_skill_directory_rejects_a_directory_without_a_card(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        skill_root(tmp_path)


def test_the_agent_reads_the_same_text_the_prompt_engine_sends() -> None:
    """The Skill tool returns the card body verbatim, so it must have no placeholders."""
    cards = {
        "fact-chain-extract": EXTRACT_PROMPT,
        "fact-chain-verify": VERIFY_PROMPT,
        "fact-chain-translate": TRANSLATE_PROMPT,
    }

    for name, prompt in cards.items():
        body = str(load_skill(FACT_CHAIN_SKILL_DIRS[name]).content).strip()
        assert "{{" not in body, f"{name} still has an unrendered placeholder"
        assert body == prompt, f"{name} card and prompt text diverged"


def test_extract_card_lists_the_canonical_field_ids() -> None:
    body = str(load_skill(FACT_CHAIN_SKILL_DIRS["fact-chain-extract"]).content)

    listed = body.split("field_id (one of: ", 1)[1].split(")", 1)[0]
    assert [field.strip() for field in listed.split(",")] == list(ALLOWED_FIELD_IDS)
