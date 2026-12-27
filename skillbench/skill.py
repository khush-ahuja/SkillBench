"""Reading SKILL.md files (the Agent Skills format: YAML frontmatter, then Markdown)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Skill:
    path: Path                      # the SKILL.md file
    meta: dict = field(default_factory=dict)
    body: str = ""
    error: str | None = None        # set when the frontmatter can't be read

    @property
    def dir(self) -> Path:
        return self.path.parent

    @property
    def name(self) -> str:
        return str(self.meta.get("name") or "")

    @property
    def description(self) -> str:
        d = self.meta.get("description")
        return " ".join(str(d).split()) if d else ""


def load_skill(path: str | Path) -> Skill:
    path = Path(path)
    if path.is_dir():
        path = path / "SKILL.md"
    text = path.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
    if not text.startswith("---"):
        return Skill(path, body=text, error="no YAML frontmatter: the file must start with ---")
    end = text.find("\n---", 3)
    if end < 0:
        return Skill(path, body=text, error="the frontmatter is never closed with ---")
    head, body = text[3:end], text[end + 4:].lstrip("\n")
    try:
        meta = yaml.safe_load(head)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        where = f" (line {mark.line + 2})" if mark else ""
        return Skill(path, body=body, error=f"the frontmatter is not valid YAML{where}")
    if not isinstance(meta, dict):
        return Skill(path, body=body, error="the frontmatter is not a set of key: value fields")
    return Skill(path, meta, body)


def find_skills(root: str | Path) -> list[Skill]:
    """Every SKILL.md under `root`, in path order."""
    root = Path(root)
    if root.is_file():
        return [load_skill(root)]
    return [load_skill(p) for p in sorted(root.rglob("SKILL.md")) if ".git" not in p.parts]
