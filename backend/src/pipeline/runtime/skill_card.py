"""Load one AgentScope skill directory and expose its instruction text.

A skill is a directory whose ``SKILL.md`` has ``name`` and ``description`` front
matter. The directory is registered on the agent toolkit through AgentScope's
local loader; this module only resolves the path and reads the instruction.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import frontmatter


def skill_dir(package_file: str | Path, *parts: str) -> Path:
    """Return the skill directory under the module's package, e.g. ``skill_dir(__file__, "extract_skill")``."""
    base = Path(package_file).resolve()
    root = base.parent if base.is_file() else base
    return root.joinpath(*parts)


def skill_root(directory: str | Path) -> str:
    """Return ``directory`` as a skill root, refusing a directory without SKILL.md."""
    root = Path(directory).resolve()
    if not (root / "SKILL.md").is_file():
        raise FileNotFoundError(f"{root} has no SKILL.md")
    return str(root)


def load_skill(directory: str | Path) -> Any:
    """Parse the skill card in ``directory`` (front matter plus instructions)."""
    return frontmatter.loads((Path(skill_root(directory)) / "SKILL.md").read_text(encoding="utf-8-sig"))


def render_instruction(directory: str | Path, **values: str) -> str:
    """Render the skill body, substituting ``{{name}}`` placeholders."""
    text = str(load_skill(directory).content).strip()
    for name, value in values.items():
        text = text.replace("{{" + name + "}}", value)
    return text


def instruction(directory: str | Path, **values: str) -> str:
    """Return the rendered instruction of the skill in ``directory``."""
    return render_instruction(directory, **values)


__all__ = ["instruction", "load_skill", "render_instruction", "skill_dir", "skill_root"]
