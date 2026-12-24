"""Fail if tracked text looks like a private key or a live credential assignment.

This script does not contain a private address list. Run the release denylist
on a maintainer machine before a public push. That list stays out of git.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NEEDLES = (
    "-----BEGIN PRIVATE KEY-----",
    "-----BEGIN RSA PRIVATE KEY-----",
    "-----BEGIN OPENSSH PRIVATE KEY-----",
    "-----BEGIN EC PRIVATE KEY-----",
    "PRIVATE KEY-----",
    "AKIA",
    "xoxb-",
    "ghp_",
    "github_pat_",
)
# Product names that must not appear in the public tree. Matched case-insensitively.
NAME_NEEDLES = ("vistmaster",)
SKIP = {".git", ".venv", "var", "__pycache__"}
bad = []
for path in ROOT.rglob("*"):
    if not path.is_file() or any(part in SKIP for part in path.parts):
        continue
    if path.resolve() == Path(__file__).resolve():
        continue
    if path.suffix.lower() in {".png", ".ttf", ".otf", ".woff", ".woff2"}:
        continue
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        bad.append(f"binary {path.relative_to(ROOT)}")
        continue
    folded = text.casefold()
    for needle in NEEDLES:
        if needle in text or needle.casefold() in folded:
            bad.append(f"{path.relative_to(ROOT)}: {needle}")
    for needle in NAME_NEEDLES:
        if needle.casefold() in folded:
            bad.append(f"{path.relative_to(ROOT)}: {needle}")
if bad:
    print("\n".join(bad))
    sys.exit(1)
print("public secret scan ok")
