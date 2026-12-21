"""Check that skills/SKILL_TREE.md and the skills/ folders agree.

Forward: every `[..](path/SKILL.md)` link in the tree resolves to a non-stub SKILL.md.
Reverse: every SKILL.md under skills/ (outside `_meta`) is linked from the tree.
Exit 1 with one line per problem. Run from the repo root: python scripts/check_skill_tree.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKILLS = Path("skills")
TREE = SKILLS / "SKILL_TREE.md"
LINK = re.compile(r"\]\(([^)#\s]+SKILL\.md)\)")
MIN_BODY_CHARS = 200  # body after frontmatter; shorter counts as a stub


def body_length(text: str) -> int:
    if text.startswith("---"):
        parts = text.split("---", 2)
        text = parts[2] if len(parts) == 3 else ""
    return len(text.strip())


def check() -> list[str]:
    problems: list[str] = []
    linked: set[Path] = set()
    for rel in LINK.findall(TREE.read_text(encoding="utf-8")):
        path = (TREE.parent / rel).resolve()
        linked.add(path)
        if not path.is_file():
            problems.append(f"missing: {rel} is linked in SKILL_TREE.md but does not exist")
        elif body_length(path.read_text(encoding="utf-8")) < MIN_BODY_CHARS:
            problems.append(f"stub: {rel} has under {MIN_BODY_CHARS} characters of body")
    for skill_md in sorted(SKILLS.rglob("SKILL.md")):
        if "_meta" in skill_md.parts[1:2]:
            continue
        if skill_md.resolve() not in linked:
            problems.append(f"unlisted: {skill_md.as_posix()} is not linked from SKILL_TREE.md")
    return problems


if __name__ == "__main__":
    found = check()
    print("\n".join(found) if found else "SKILL_TREE.md and skills/ agree.")
    sys.exit(1 if found else 0)
