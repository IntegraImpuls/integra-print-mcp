#!/usr/bin/env python3
"""The studio has no password login. This command does not change users.json."""
from __future__ import annotations

import sys


def main() -> int:
    print("Вход по паролю в студии отключён. Файл пользователей не менялся.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
