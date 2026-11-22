"""References must not link to other reference files (one level deep only)."""
import re
from pathlib import Path

REFS = Path(__file__).resolve().parent.parent / "skills" / "tofucheck" / "references"


def test_references_do_not_link_to_each_other():
    names = {p.name for p in REFS.glob("*.md")}
    for p in REFS.glob("*.md"):
        for target in re.findall(r"\]\(([^)#]+)", p.read_text(encoding="utf-8")):
            assert Path(target).name not in names, f"{p.name} links to {target}"
