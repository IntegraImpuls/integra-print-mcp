"""Russian and English strings for the public confirm and accept pages.

The confirmation phrase the server compares stays the protocol value.
Labels around it follow the page language.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_PATH = Path(__file__).with_name("messages.json")


@lru_cache(maxsize=1)
def _catalog() -> dict:
    return json.loads(_PATH.read_text(encoding="utf-8"))


def language(header: str, query: str = "") -> str:
    choice = (query or "").strip().lower()
    if choice in {"ru", "en"}:
        return choice
    folded = (header or "").casefold()
    if folded.startswith("en") or ",en" in folded:
        return "en"
    return "ru"


def text(lang: str, group: str, key: str, **values: object) -> str:
    catalog = _catalog().get(group) or {}
    chosen = catalog.get(lang) or catalog.get("ru") or {}
    template = str(chosen.get(key) or key)
    if values:
        return template.format(**values)
    return template


def client_pack(lang: str) -> dict:
    """Strings the confirm page script reads. No tokens and no addresses."""
    confirm = (_catalog().get("confirm") or {}).get(lang) or {}
    return {
        "theme": confirm.get("theme") or "Тема",
        "system": confirm.get("theme_system") or "Как в системе",
        "light": confirm.get("theme_light") or "Светлая",
        "dark": confirm.get("theme_dark") or "Тёмная",
        "copied": confirm.get("copied") or "Скопировано",
        "copy_failed": confirm.get("copy_failed") or "Не удалось скопировать. Код выделен — скопируйте его вручную.",
    }
