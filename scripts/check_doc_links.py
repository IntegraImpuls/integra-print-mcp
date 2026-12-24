"""Check relative Markdown links that point at files in this repository."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
missing = []
for path in ROOT.rglob("*.md"):
    if any(part in {".git", ".venv"} for part in path.parts):
        continue
    text = path.read_text(encoding="utf-8")
    for match in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", text):
        target = match.group(1).split("#", 1)[0].strip()
        if not target or target.startswith(("http://", "https://", "mailto:")):
            continue
        dest = (path.parent / target).resolve()
        if not dest.exists():
            missing.append(f"{path.relative_to(ROOT)} -> {target}")
if missing:
    print("\n".join(missing))
    sys.exit(1)
print("doc links ok")
