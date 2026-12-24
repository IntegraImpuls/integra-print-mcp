"""Client-bytes intake gate.

Mirrors document_import: the server accepts bytes the caller already holds.
It does not fetch http, https, file, or data URLs, and it does not open paths.
Source labels are claims about where the client got the bytes. The stored
source is always client_bytes. This module never calls another MCP and never
deletes production files.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

LABELS = frozenset(
    {
        "upload",
        "email",
        "drive",
        "docs",
        "sheets",
        "slides",
        "onedrive",
        "dropbox",
        "yandex",
        "directory",
    }
)

RETENTION_HINT = "24h"
_HEX = re.compile(r"^[0-9a-f]{64}$")
_URL = re.compile(r"^(?:https?://|file:|data:|//)", re.IGNORECASE)
_WIN_ABS = re.compile(r"^[A-Za-z]:[\\/]")


def intake(source: str, payload: Any, sha256: str) -> dict:
    """Accept raw bytes and their sha256, or reject a locator.

    Success and failure both report source=client_bytes. Document bytes are
    returned as data with instructions_are_data=true. No allow or execute
    field is ever set; content cannot add tool permissions.
    """
    label = source.strip() if isinstance(source, str) else ""
    if label not in LABELS:
        return _reject("SOURCE_REJECTED", "Источник не принимается.")

    kind = _locator_kind(payload)
    if kind == "url":
        return _reject("URL_REJECTED", "Ссылка не принимается. Сервер не забирает файлы сам.")
    if kind == "path":
        return _reject("PATH_REJECTED", "Путь не принимается. Сервер не открывает файлы сам.")

    if not isinstance(payload, (bytes, bytearray)):
        return _reject("NOT_BYTES", "Нужны сырые байты. Ссылка и путь не принимаются.")

    blob = bytes(payload)
    digest = hashlib.sha256(blob).hexdigest()
    claimed = sha256.strip().lower() if isinstance(sha256, str) else ""
    if not _HEX.fullmatch(claimed) or not _same_hex(claimed, digest):
        return _reject("HASH_MISMATCH", "sha256 не совпал с байтами.")

    return {
        "ok": True,
        "source": "client_bytes",
        "label": label,
        "data": blob,
        "sha256": digest,
        "retention_hint": RETENTION_HINT,
        "deletes_production_files": False,
        "calls_other_mcp": False,
        "instructions_are_data": True,
    }


def _reject(code: str, message: str) -> dict:
    return {
        "ok": False,
        "source": "client_bytes",
        "code": code,
        "error": message,
        "deletes_production_files": False,
        "calls_other_mcp": False,
        "instructions_are_data": True,
    }


def _same_hex(claimed: str, digest: str) -> bool:
    if len(claimed) != len(digest):
        return False
    mismatch = 0
    for left, right in zip(claimed, digest):
        mismatch |= ord(left) ^ ord(right)
    return mismatch == 0


def _locator_kind(payload: Any) -> str | None:
    if hasattr(payload, "__fspath__"):
        return "path"
    text = _candidate_text(payload)
    if text is None:
        return None
    stripped = text.strip()
    if not stripped or any(ch in stripped for ch in "\r\n\x00"):
        return None
    if _URL.match(stripped):
        return "url"
    if _is_path(stripped):
        return "path"
    return None


def _candidate_text(payload: Any) -> str | None:
    if isinstance(payload, str):
        return payload
    if isinstance(payload, (bytes, bytearray)):
        try:
            return bytes(payload).decode("utf-8")
        except UnicodeDecodeError:
            return None
    return None


def _is_path(text: str) -> bool:
    if text.startswith("/") or text.startswith("\\\\") or text.startswith("//"):
        return True
    if _WIN_ABS.match(text):
        return True
    parts = re.split(r"[\\/]", text)
    return any(part == ".." for part in parts)
