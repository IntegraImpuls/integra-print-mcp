"""Printer catalog.

The two sample ids stay available so an unmodified install can run the
file-transport demo. An operator can add printers in STUDIO_DATA/printers.json.
A configured printer is listed and can be queried. Preparing a job for it is a
separate, explicit step and is not implied by its presence in the file.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
QUEUE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")

SAMPLES = (
    {
        "id": "tsc-te200",
        "name": "TSC TE200",
        "kind": "label",
        "queue": "TSC-TE200-RAW",
        "compatibility": "sample",
        "color": "not-applicable",
    },
    {
        "id": "canon-mp495",
        "name": "Canon PIXMA MP495",
        "kind": "document",
        "queue": "Canon-MP495",
        "compatibility": "sample",
        "color": "DEGRADED",
    },
)


def catalog(data: Path | None) -> list[dict]:
    items = [dict(row) for row in SAMPLES]
    known = {row["id"] for row in items}
    if data is None:
        return items
    path = Path(data) / "printers.json"
    if not path.is_file():
        return items
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return items
    rows = payload.get("printers") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return items
    for row in rows:
        if not isinstance(row, dict):
            continue
        ident = str(row.get("id") or "").strip().lower()
        kind = str(row.get("kind") or "")
        queue = str(row.get("queue") or "")
        name = str(row.get("name") or ident)[:80]
        if not ID_RE.fullmatch(ident) or ident in known or kind not in {"label", "document"}:
            continue
        if not QUEUE_RE.fullmatch(queue):
            continue
        items.append({
            "id": ident,
            "name": name,
            "kind": kind,
            "queue": queue,
            "compatibility": "operator-configured",
            "color": "unknown",
        })
        known.add(ident)
    return items


def find(data: Path | None, value: str) -> dict | None:
    name = str(value or "").strip().lower()
    for row in catalog(data):
        if row["id"] == name:
            return row
    return None
