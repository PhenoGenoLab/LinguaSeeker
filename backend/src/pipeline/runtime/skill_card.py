"""Load one AgentScope skill directory and expose its instruction text.

A skill is a directory whose ``SKILL.md`` has ``name`` and ``description`` front
matter. The directory is registered on the agent toolkit through AgentScope's
local loader; this module only resolves the path and reads the instruction.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import frontmatter
import yaml
from frontmatter.default_handlers import YAMLHandler


def _safe_yaml_handler() -> YAMLHandler:
    """Return a YAML handler pinned to the pure-Python SafeLoader.

    python-frontmatter prefers the compiled ``CSafeLoader`` whenever the host
    PyYAML wheel ships libyaml. On PyYAML 6.0.x that C loader mis-parses some
    plain scalar metadata and raises ``ConstructorError`` where the pure-Python
    ``SafeLoader`` succeeds, so CI and local runs diverge silently. Pinning the
    loader here makes skill-card parsing identical on every host.
    """

    handler = YAMLHandler()

    def load(fm: str, **kwargs: object) -> object:
        kwargs.setdefault("Loader", yaml.SafeLoader)
        return yaml.load(fm, **kwargs)

    handler.load = load  # type: ignore[method-assign]
    return handler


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
    return frontmatter.loads(
        (Path(skill_root(directory)) / "SKILL.md").read_text(encoding="utf-8-sig"), handler=_safe_yaml_handler()
    )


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
