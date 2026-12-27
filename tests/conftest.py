import textwrap
from pathlib import Path

import pytest


def write_skill(root: Path, folder: str, frontmatter: str, body: str = "Do the thing.\n", files=()) -> Path:
    d = root / folder
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(f"---\n{textwrap.dedent(frontmatter).strip()}\n---\n{body}")
    for f in files:
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_text("x")
    return d


@pytest.fixture
def make(tmp_path):
    return lambda *a, **k: write_skill(tmp_path, *a, **k)
