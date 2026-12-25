"""Assemble a document the MCP client sends in pieces.

Clients that cannot put a whole file in one tool argument send numbered
chunks of bytes they already hold. The server never fetches a URL. A finished
assembly is at most 8 MiB. An incomplete set is not a document.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

MAX_CHUNKS = 8
MAX_CHUNK_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024
_ID = re.compile(r"^[a-z0-9]{16,64}$")


def accept_chunk(data: Path, client: str, args: dict) -> dict:
    ident = str(args.get("chunk_id") or "")
    if not _ID.fullmatch(ident):
        return _fail("CHUNK_ID", "Нужен chunk_id из строчных букв и цифр.")
    try:
        index = int(args.get("chunk_index"))
        count = int(args.get("chunk_count"))
    except (TypeError, ValueError):
        return _fail("CHUNK_RANGE", "Нужны номер и число частей.")
    if count < 1 or count > MAX_CHUNKS or index < 0 or index >= count:
        return _fail("CHUNK_RANGE", "Число частей вне допустимого диапазона.")
    raw = args.get("chunk_base64")
    if not isinstance(raw, str) or not raw.strip():
        return _fail("CHUNK_BYTES", "Нужны байты части.")
    import base64
    try:
        blob = base64.b64decode(raw, validate=True)
    except Exception:
        return _fail("CHUNK_BYTES", "Часть не разбирается.")
    if not blob or len(blob) > MAX_CHUNK_BYTES:
        return _fail("CHUNK_BYTES", "Часть пустая или длиннее 1 МиБ.")
    folder = _folder(data, client, ident)
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    os.chmod(folder, 0o700)
    meta_path = folder / "meta.json"
    meta = {"count": count, "parts": {}}
    if meta_path.is_file():
        try:
            loaded = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return _fail("CHUNK_CONFLICT", "Набор частей повреждён.")
        if int(loaded.get("count") or 0) != count:
            return _fail("CHUNK_CONFLICT", "Число частей не совпало с уже принятым.")
        meta = loaded
    part_name = f"{index}.bin"
    target = folder / part_name
    if target.is_file() and target.read_bytes() != blob:
        return _fail("CHUNK_CONFLICT", "Эта часть уже принята с другими байтами.")
    target.write_bytes(blob)
    os.chmod(target, 0o600)
    parts = meta.setdefault("parts", {})
    parts[str(index)] = hashlib.sha256(blob).hexdigest()
    total = sum((folder / f"{i}.bin").stat().st_size for i in range(count) if (folder / f"{i}.bin").is_file())
    if total > MAX_TOTAL_BYTES:
        target.unlink(missing_ok=True)
        return _fail("INPUT_TOO_LARGE", "Собранный документ длиннее 8 МиБ.")
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    if len(parts) < count:
        return {"ok": True, "partial": True, "received": len(parts), "count": count, "chunk_id": ident}
    pieces = [(folder / f"{i}.bin").read_bytes() for i in range(count)]
    body = b"".join(pieces)
    for path in folder.iterdir():
        path.unlink(missing_ok=True)
    folder.rmdir()
    return {"ok": True, "partial": False, "data": body, "sha256": hashlib.sha256(body).hexdigest()}


def _folder(data: Path, client: str, ident: str) -> Path:
    safe_client = "".join(ch for ch in (client or "local") if ch.isalnum())[:40] or "local"
    return data / "chunks" / safe_client / ident


def _fail(code: str, message: str) -> dict:
    return {"ok": False, "partial": False, "code": code, "error": message}
