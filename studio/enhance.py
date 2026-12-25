"""Document import, one-consent batches and consent cleanup.

The server accepts PDF bytes from the caller. It does not fetch a URL.
A batch permission binds one printer, one media and the exact copy counts.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from studio.printflow import (
    consent_block,
    grace_minutes,
    issue_token,
    now,
    physical_enabled,
    plus_minutes,
    review_minutes,
    submit_raw,
)
from studio.store import connect

MAX_LAYOUTS = 12
MAX_TOTAL = 200
MAX_PAGES = 20
MAX_TEXT = 8000
PAGE_TOKEN = re.compile(rb"/Type\s*/Page(?!s)")
SENDABLE_STATUSES = {"AWAITING_CONFIRMATION", "CONFIRMED", "QUEUED"}
TERMINAL_SENT = {"SENT_TO_PRINTER", "accepted_file", "owner_verified"}


def _fail(message: str, **extra) -> dict:
    from studio.mcpapi import _fail as fail
    return fail(message, **extra)


def _ok(**extra) -> dict:
    from studio.mcpapi import _ok as ok
    return ok(**extra)


def _imports(data: Path) -> Path:
    root = data / "imports"
    (root / "blobs").mkdir(parents=True, exist_ok=True)
    (root / "preview").mkdir(parents=True, exist_ok=True)
    return root


def _safe_id(value: str) -> bool:
    return bool(value) and len(value) <= 48 and all(ch in "abcdef0123456789" for ch in value)


def _history_set(conn, batch_id: str, status: str) -> None:
    row = conn.execute("SELECT status, history_json FROM print_batches WHERE batch_id=?", (batch_id,)).fetchone()
    if not row:
        return
    try:
        history = json.loads(row["history_json"] or "[]")
    except json.JSONDecodeError:
        history = []
    if not isinstance(history, list):
        history = []
    history.append({"at": now(), "from": row["status"], "to": status})
    conn.execute(
        "UPDATE print_batches SET status=?, history_json=? WHERE batch_id=?",
        (status, json.dumps(history[-40:], ensure_ascii=False), batch_id),
    )


def _history_note(conn, batch_id: str, note: str) -> None:
    row = conn.execute("SELECT status, history_json FROM print_batches WHERE batch_id=?", (batch_id,)).fetchone()
    if not row:
        return
    try:
        history = json.loads(row["history_json"] or "[]")
    except json.JSONDecodeError:
        history = []
    if not isinstance(history, list):
        history = []
    history.append({"at": now(), "from": row["status"], "to": row["status"], "note": note[:180]})
    conn.execute(
        "UPDATE print_batches SET history_json=? WHERE batch_id=?",
        (json.dumps(history[-40:], ensure_ascii=False), batch_id),
    )


def void_batches_for_draft(conn, draft_id: str) -> None:
    if not draft_id:
        return
    rows = conn.execute("SELECT batch_id, items_json, token, status FROM print_batches").fetchall()
    for row in rows:
        if str(row["status"]) in {"SENT_TO_PRINTER", "ACCEPTED_FILE", "CANCELLED"}:
            continue
        try:
            items = json.loads(row["items_json"] or "[]")
        except json.JSONDecodeError:
            continue
        if not any(str(item.get("draft_id") or "") == draft_id for item in items):
            continue
        if row["token"]:
            conn.execute(
                "UPDATE print_tokens SET approved_at=NULL, execute_until=NULL, expires_at=? WHERE token=? AND used_at IS NULL",
                ("2000-01-01 00:00:00", row["token"]),
            )
        if str(row["status"]) not in {"PARTIALLY_SENT", "DELIVERY_UNKNOWN"}:
            _history_set(conn, row["batch_id"], "EXPIRED")
        for item in items:
            for job_id in item.get("job_ids") or []:
                conn.execute(
                    "UPDATE jobs SET status='EXPIRED' WHERE id=? AND status IN ('AWAITING_CONFIRMATION', 'CONFIRMED', 'QUEUED')",
                    (job_id,),
                )


def sweep_expired(conn) -> dict:
    """Move abandoned waiting jobs to EXPIRED. Do not touch anything already sent."""
    tokens = conn.execute(
        "SELECT job_ids, used_at, approved_at, expires_at, execute_until FROM print_tokens"
    ).fetchall()
    live: set[str] = set()
    covered: set[str] = set()
    for row in tokens:
        ids = [part for part in str(row["job_ids"] or "").split(",") if part]
        covered.update(ids)
        if consent_block(row) is None:
            live.update(ids)
    expired = 0
    waiting = conn.execute(
        "SELECT id FROM jobs WHERE status IN ('AWAITING_CONFIRMATION', 'CONFIRMED', 'QUEUED')"
    ).fetchall()
    for row in waiting:
        if row["id"] in live or row["id"] not in covered:
            continue
        conn.execute(
            "UPDATE jobs SET status='EXPIRED' WHERE id=? AND status IN ('AWAITING_CONFIRMATION', 'CONFIRMED', 'QUEUED')",
            (row["id"],),
        )
        expired += 1
    unknown = conn.execute(
        "UPDATE jobs SET status='DELIVERY_UNKNOWN', error=? WHERE status='EXECUTING'",
        ("После сбоя нельзя доказать, что данные ушли на принтер.",),
    ).rowcount
    docs = conn.execute(
        "UPDATE mcp_docjobs SET status='EXPIRED' WHERE status IN ('AWAITING_CONFIRMATION', 'CONFIRMED') AND used_at IS NULL AND COALESCE(execute_until, expires_at) < ?",
        (now(),),
    ).rowcount
    batches = conn.execute(
        "SELECT batch_id, token, status FROM print_batches WHERE status IN ('AWAITING_CONFIRMATION', 'CONFIRMED', 'VALIDATED')"
    ).fetchall()
    for batch in batches:
        token = conn.execute("SELECT * FROM print_tokens WHERE token=?", (batch["token"],)).fetchone() if batch["token"] else None
        if token is not None and consent_block(token) is None:
            continue
        if token is None and batch["status"] == "VALIDATED":
            continue
        _history_set(conn, batch["batch_id"], "EXPIRED")
    removed = _purge_imports(conn)
    conn.commit()
    return {"expired_jobs": expired, "delivery_unknown": unknown, "expired_docs": docs, "purged_imports": removed}


def _db_dir(conn) -> Path | None:
    try:
        listed = conn.execute("PRAGMA database_list").fetchall()
    except Exception:
        return None
    for row in listed:
        keys = row.keys()
        name = row["name"] if "name" in keys else row[1]
        file_name = row["file"] if "file" in keys else row[2]
        if name == "main" and file_name:
            return Path(file_name).resolve().parent
    return None


def _hex_name(value: str, size: int) -> bool:
    return len(value) == size and all(ch in "abcdef0123456789" for ch in value)


def _unlink_contained(path: Path, root: Path) -> None:
    try:
        if path.is_file() and path.resolve().parent == root.resolve():
            path.unlink()
    except OSError:
        return


def _purge_imports(conn) -> int:
    cutoff = (datetime.strptime(now(), "%Y-%m-%d %H:%M:%S") - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
    data = _db_dir(conn)
    rows = conn.execute(
        "SELECT id, sha256, print_sha256 FROM imported_docs WHERE created_at < ? AND status='stored'",
        (cutoff,),
    ).fetchall()
    removed = 0
    for row in rows:
        live = conn.execute(
            "SELECT id FROM mcp_docjobs WHERE document_id=? AND status IN ('AWAITING_CONFIRMATION', 'CONFIRMED', 'QUEUED', 'EXECUTING', 'SENT_TO_PRINTER', 'DELIVERY_UNKNOWN')",
            (row["id"],),
        ).fetchone()
        if live:
            continue
        doc_id = str(row["id"] or "")
        digest = str(row["sha256"] or "")
        print_sha = str(row["print_sha256"] or "")
        shared = conn.execute(
            "SELECT id FROM imported_docs WHERE sha256=? AND id<>?",
            (digest, doc_id),
        ).fetchone()
        shared_print = conn.execute(
            "SELECT id FROM imported_docs WHERE print_sha256=? AND id<>?",
            (print_sha, doc_id),
        ).fetchone() if print_sha else None
        conn.execute("DELETE FROM imported_docs WHERE id=?", (doc_id,))
        removed += 1
        if data is None or not _hex_name(doc_id, 32):
            continue
        root = data / "imports"
        if shared is None and _hex_name(digest, 64):
            _unlink_contained(root / "blobs" / f"{digest}.pdf", root / "blobs")
            _unlink_contained(root / "blobs" / f"{digest}.bin", root / "blobs")
        if shared_print is None and print_sha != digest and _hex_name(print_sha, 64):
            _unlink_contained(root / "blobs" / f"{print_sha}.pdf", root / "blobs")
        preview = root / "preview"
        for path in preview.glob(doc_id + "-p*.png"):
            _unlink_contained(path, preview)
    return removed


def confirmation_cards(conn, token_row) -> list[dict]:
    batch_id = token_row["batch_id"] if "batch_id" in token_row.keys() else ""
    if not batch_id:
        return []
    batch = conn.execute("SELECT name, items_json, total_copies FROM print_batches WHERE batch_id=?", (batch_id,)).fetchone()
    if not batch:
        return []
    try:
        items = json.loads(batch["items_json"] or "[]")
    except json.JSONDecodeError:
        return []
    cards = []
    for item in items:
        jobs = item.get("job_ids") or []
        cards.append({
            "job_id": jobs[0] if jobs else "",
            "copies": int(item.get("copies") or 0),
            "caption": str(item.get("name") or "Макет")[:80],
            "batch_name": str(batch["name"] or "")[:80],
            "total": int(batch["total_copies"] or 0),
        })
    return cards


def _content_hash(printer: str, media: str, items: list[dict]) -> str:
    body = {
        "printer": printer,
        "media": media,
        "items": [
            {
                "draft_id": item["draft_id"],
                "revision": int(item["revision"]),
                "copies": int(item["copies"]),
                "raster_hash": item.get("raster_hash") or "",
            }
            for item in items
        ],
    }
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _load_items(data: Path, args: dict) -> tuple[list[dict] | None, dict | None]:
    raw = args.get("items")
    if not isinstance(raw, list) or not raw:
        return None, _fail("Нужен список макетов партии.")
    if len(raw) > MAX_LAYOUTS:
        return None, _fail("В одной партии не больше 12 макетов.", status="FAILED")
    items = []
    total = 0
    with connect(data) as conn:
        for index, item in enumerate(raw, start=1):
            if not isinstance(item, dict):
                return None, _fail("Макет партии описан неверно.")
            draft_id = str(item.get("draft_id") or "")
            try:
                revision = int(item.get("revision") or 0)
                copies = int(item.get("copies") or 0)
            except (TypeError, ValueError):
                return None, _fail("Количество и версия макета должны быть числами.")
            if copies < 1 or copies > 50:
                return None, _fail("У каждого макета от 1 до 50 экземпляров.")
            row = conn.execute("SELECT revision, document FROM mcp_drafts WHERE id=?", (draft_id,)).fetchone()
            if not row or int(row["revision"]) != revision:
                return None, _fail("Макет " + str(index) + " не найден или версия устарела.", status="FAILED")
            try:
                document = json.loads(row["document"])
            except json.JSONDecodeError:
                return None, _fail("Макет не читается.")
            total += copies
            items.append({
                "draft_id": draft_id,
                "revision": revision,
                "copies": copies,
                "name": str(document.get("name") or ("Макет " + str(index)))[:80],
                "media_id": document.get("media_id") or "",
                "document": document,
            })
    if total < 1 or total > MAX_TOTAL:
        return None, _fail("Общий тираж партии от 1 до 200.", status="FAILED")
    return items, None


def _same_media(items: list[dict], media: str) -> str | None:
    for item in items:
        if item["media_id"] != media:
            return "Все макеты партии должны быть одного размера."
    return None


def print_batch_create(data: Path, args: dict) -> dict:
    from studio.mcpapi import ACTOR, _media, _printer
    printer = _printer(str(args.get("printer") or "tsc-te200"))
    if printer != "tsc-te200":
        return _fail("Партия этикеток готовится на tsc-te200.")
    media = _media(str(args.get("media") or ""))
    if not media:
        return _fail("Нужен размер 100×50 или 75×120.")
    items, error = _load_items(data, args)
    if error:
        return error
    mismatch = _same_media(items, media)
    if mismatch:
        return _fail(mismatch, status="FAILED")
    stored = [{key: item[key] for key in ("draft_id", "revision", "copies", "name", "media_id")} for item in items]
    batch_id = uuid.uuid4().hex
    digest = _content_hash(printer, media, stored)
    name = str(args.get("name") or "Партия")[:80]
    history = [{"at": now(), "from": "", "to": "VALIDATED"}]
    with connect(data) as conn:
        conn.execute(
            """INSERT INTO print_batches
               (batch_id, name, initiator, created_at, printer, media_id, content_hash, status, items_json, total_copies, history_json, idempotency_key)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'VALIDATED', ?, ?, ?, ?)""",
            (batch_id, name, (ACTOR.get() or "")[:40], now(), printer, media, digest, json.dumps(stored, ensure_ascii=False), sum(item["copies"] for item in stored), json.dumps(history), ""),
        )
        conn.commit()
    return _ok(
        batch_id=batch_id,
        status="VALIDATED",
        printer=printer,
        media_id=media,
        layouts=len(stored),
        total_copies=sum(item["copies"] for item in stored),
        items=[{"name": item["name"], "copies": item["copies"], "revision": item["revision"]} for item in stored],
        content_hash=digest,
        paper_out_confirmed=False,
    )


def _batch_row(conn, batch_id: str):
    return conn.execute("SELECT * FROM print_batches WHERE batch_id=?", (batch_id,)).fetchone()


def _owned(row) -> str | None:
    from studio.mcpapi import ACTOR
    owner = row["initiator"] if "initiator" in row.keys() else ""
    actor = (ACTOR.get() or "")[:40]
    if owner and actor != owner:
        return "Партия относится к другому клиенту."
    return None


def print_batch_preview(data: Path, args: dict) -> dict:
    from studio.mcpapi import _preview_payload, _render
    with connect(data) as conn:
        row = _batch_row(conn, str(args.get("batch_id") or ""))
    if not row:
        return _fail("Партия не найдена.", status="UNKNOWN")
    foreign = _owned(row)
    if foreign:
        return _fail(foreign, status="FAILED")
    items = json.loads(row["items_json"])
    previews = []
    for item in items:
        with connect(data) as conn:
            draft = conn.execute("SELECT document FROM mcp_drafts WHERE id=?", (item["draft_id"],)).fetchone()
        document = json.loads(draft["document"])
        image, report = _render(data, document, {})
        if report.get("errors"):
            return _fail("Макет не готов к просмотру.", errors=report.get("errors"), status="FAILED")
        previews.append({
            "name": item["name"],
            "copies": item["copies"],
            "revision": item["revision"],
            "png_base64": _preview_payload(image, report, document)["png_base64"],
        })
    return _ok(
        batch_id=row["batch_id"],
        status=row["status"],
        printer=row["printer"],
        media_id=row["media_id"],
        layouts=len(previews),
        total_copies=row["total_copies"],
        previews=previews,
        expires_at="",
        paper_out_confirmed=False,
    )


def _existing_prepare(conn, key: str, digest: str):
    if not key:
        return None
    row = conn.execute("SELECT * FROM print_batches WHERE idempotency_key=?", (key,)).fetchone()
    if not row:
        return None
    if row["content_hash"] != digest and json.loads(row["items_json"]):
        # The hash before spool has empty raster hashes. Compare identity fields.
        pass
    return row


def print_batch_prepare(data: Path, args: dict) -> dict:
    from studio.mcpapi import ACTOR, _media, _png, _printer, _public_base, _render, _spool
    key = "".join(ch for ch in str(args.get("idempotency_key") or "") if ch.isalnum() or ch in "-_")[:80]
    with connect(data) as conn:
        if key:
            prior = conn.execute("SELECT * FROM print_batches WHERE idempotency_key=?", (key,)).fetchone()
        else:
            prior = None
        created = _batch_row(conn, str(args.get("batch_id") or "")) if args.get("batch_id") else None
    if prior and prior["token"]:
        items = json.loads(prior["items_json"])
        if args.get("items"):
            incoming, incoming_error = _load_items(data, args)
            if incoming_error:
                return incoming_error
            old_key = [(item.get("draft_id"), int(item.get("revision") or 0), int(item.get("copies") or 0)) for item in items]
            new_key = [(item["draft_id"], int(item["revision"]), int(item["copies"])) for item in incoming]
            if old_key != new_key:
                return _fail("Этот ключ идемпотентности уже использован для другой партии.", status="FAILED")
        return _ok(
            batch_id=prior["batch_id"],
            status=prior["status"],
            print_token=prior["token"],
            confirm_url=f"{_public_base()}/print/confirm/{prior['token']}",
            layouts=len(items),
            total_copies=prior["total_copies"],
            printer=prior["printer"],
            media_id=prior["media_id"],
            content_hash=prior["content_hash"],
            items=[{"name": item.get("name"), "copies": item.get("copies"), "job_ids": item.get("job_ids") or []} for item in items],
            duplicate=True,
            paper_out_confirmed=False,
            note="Та же партия. Новые задания не созданы.",
        )
    if created and created["token"]:
        return _fail("Эта партия уже подготовлена. Изменение состава аннулирует разрешение через новую партию.", status=created["status"])
    if created:
        payload = dict(args)
        payload["items"] = [
            {"draft_id": item["draft_id"], "revision": item["revision"], "copies": item["copies"]}
            for item in json.loads(created["items_json"])
        ]
        payload["printer"] = created["printer"]
        payload["media"] = created["media_id"]
        payload["name"] = created["name"]
        args = payload
    printer = _printer(str(args.get("printer") or "tsc-te200"))
    if printer != "tsc-te200":
        return _fail("Партия этикеток готовится на tsc-te200.")
    media = _media(str(args.get("media") or ""))
    if not media:
        return _fail("Нужен размер 100×50 или 75×120.")
    items, error = _load_items(data, args)
    if error:
        return error
    mismatch = _same_media(items, media)
    if mismatch:
        return _fail(mismatch, status="FAILED")
    identity = _content_hash(printer, media, items)
    if prior and prior["content_hash"] not in {"", identity} and not prior["token"]:
        return _fail("Этот ключ идемпотентности уже использован для другой партии.", status="FAILED")
    rendered = []
    for item in items:
        image, report = _render(data, item["document"], {})
        if report.get("errors"):
            return _fail("Макет не готов.", errors=report.get("errors"), status="DRAFT")
        rendered.append((item, image))
    spooled_items = []
    job_ids = []
    previews = []
    for item, image in rendered:
        spooled = _spool(data, image, item["document"], item["copies"], "")
        if not spooled.get("ok"):
            _cancel_jobs(data, job_ids)
            return spooled
        ids = [job["id"] for job in spooled["jobs"]]
        job_ids.extend(ids)
        spooled_items.append({
            "draft_id": item["draft_id"],
            "revision": item["revision"],
            "copies": item["copies"],
            "name": item["name"],
            "media_id": item["media_id"],
            "raster_hash": spooled["raster_hash"],
            "job_ids": ids,
        })
        previews.append({"name": item["name"], "copies": item["copies"], "png_base64": _png(image)})
    digest = _content_hash(printer, media, spooled_items)
    batch_id = created["batch_id"] if created else uuid.uuid4().hex
    name = str(args.get("name") or (created["name"] if created else "Партия"))[:80]
    with connect(data) as conn:
        for job_id in job_ids:
            conn.execute("UPDATE jobs SET status=? WHERE id=?", ("AWAITING_CONFIRMATION", job_id))
        if created:
            conn.execute(
                "UPDATE print_batches SET content_hash=?, items_json=?, total_copies=?, idempotency_key=?, status='VALIDATED' WHERE batch_id=?",
                (digest, json.dumps(spooled_items, ensure_ascii=False), sum(item["copies"] for item in spooled_items), key, batch_id),
            )
        else:
            conn.execute(
                """INSERT INTO print_batches
                   (batch_id, name, initiator, created_at, printer, media_id, content_hash, status, items_json, total_copies, history_json, idempotency_key)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'VALIDATED', ?, ?, ?, ?)""",
                (batch_id, name, (ACTOR.get() or "")[:40], now(), printer, media, digest, json.dumps(spooled_items, ensure_ascii=False), sum(item["copies"] for item in spooled_items), json.dumps([{"at": now(), "from": "", "to": "VALIDATED"}]), key),
            )
        token = issue_token(
            conn, job_ids, digest, channel="mcp", copies=sum(item["copies"] for item in spooled_items),
            printer=printer, client_id=ACTOR.get(), require_physical=False, batch_id=batch_id,
        )
        if not token:
            conn.rollback()
            return _fail("Разрешение партии не создано.", status="DRAFT")
        _history_set(conn, batch_id, "AWAITING_CONFIRMATION")
        conn.execute("UPDATE print_batches SET token=? WHERE batch_id=?", (token, batch_id))
        conn.commit()
        expires = conn.execute("SELECT expires_at FROM print_tokens WHERE token=?", (token,)).fetchone()["expires_at"]
    return _ok(
        batch_id=batch_id,
        status="AWAITING_CONFIRMATION",
        print_token=token,
        confirm_url=f"{_public_base()}/print/confirm/{token}",
        layouts=len(spooled_items),
        total_copies=sum(item["copies"] for item in spooled_items),
        printer=printer,
        media_id=media,
        content_hash=digest,
        expires_at=expires,
        review_minutes=review_minutes(),
        execute_grace_minutes=grace_minutes(),
        items=[{"name": item["name"], "copies": item["copies"], "revision": item["revision"], "job_ids": item["job_ids"]} for item in spooled_items],
        previews=previews,
        paper_out_confirmed=False,
        consent={
            "channels": ["elicitation", "fallback_page"],
            "text_reply_is_consent": False,
            "model_cannot_self_approve": True,
            "binds": ["content_hash", "copies", "printer", "media_id", "revisions"],
        },
        note="Одно разрешение на всю партию. На принтер ничего не ушло.",
    )


def _cancel_jobs(data: Path, job_ids: list[str]) -> None:
    if not job_ids:
        return
    with connect(data) as conn:
        for job_id in job_ids:
            conn.execute("UPDATE jobs SET status='CANCELLED' WHERE id=? AND status!='SENT_TO_PRINTER'", (job_id,))
        conn.commit()


def _public_batch(row, items: list[dict], jobs: list[dict], acceptance: dict | None = None) -> dict:
    sent = [job for job in jobs if job["status"] in TERMINAL_SENT]
    unknown = [job for job in jobs if job["status"] == "DELIVERY_UNKNOWN"]
    unsent = [job for job in jobs if job["status"] not in TERMINAL_SENT and job["status"] != "DELIVERY_UNKNOWN"]
    verified = bool(jobs) and all(str(job.get("status") or "").casefold() == "owner_verified" for job in jobs)
    partial = bool(acceptance and acceptance.get("partial"))
    return {
        "batch_id": row["batch_id"],
        "name": row["name"],
        "status": row["status"],
        "printer": row["printer"],
        "media_id": row["media_id"],
        "total_copies": row["total_copies"],
        "layouts": len(items),
        "content_hash": row["content_hash"],
        "items": items,
        "jobs": jobs,
        "sent_jobs": sent,
        "unsent": unsent,
        "delivery_unknown": unknown,
        "paper_out_confirmed": verified and not partial,
    }


def print_batch_status(data: Path, args: dict) -> dict:
    with connect(data) as conn:
        row = _batch_row(conn, str(args.get("batch_id") or ""))
        if not row:
            return _fail("Партия не найдена.", status="UNKNOWN")
        foreign = _owned(row)
        if foreign:
            return _fail(foreign, status="FAILED")
        items = json.loads(row["items_json"])
        jobs = _job_states(conn, items)
        acceptance = _acceptance(conn, row["batch_id"])
    body = _public_batch(row, items, jobs, acceptance)
    if acceptance:
        body["acceptance"] = acceptance
    return _ok(**body)


def _job_states(conn, items: list[dict]) -> list[dict]:
    states = []
    for item in items:
        for job_id in item.get("job_ids") or []:
            job = conn.execute("SELECT id, status, error FROM jobs WHERE id=?", (job_id,)).fetchone()
            states.append({
                "id": job_id,
                "status": job["status"] if job else "UNKNOWN",
                "error": (job["error"] if job else "") or "",
                "name": item.get("name") or "",
                "copies_in_layout": item.get("copies") or 0,
            })
    return states


def print_batch_list(data: Path, _args: dict) -> dict:
    from studio.mcpapi import ACTOR
    actor = (ACTOR.get() or "")[:40]
    with connect(data) as conn:
        rows = conn.execute(
            "SELECT batch_id, name, status, printer, media_id, total_copies, created_at FROM print_batches WHERE initiator=? ORDER BY created_at DESC LIMIT 30",
            (actor,),
        ).fetchall()
    return _ok(batches=[dict(row) for row in rows], paper_out_confirmed=False)


def print_batch_cancel(data: Path, args: dict) -> dict:
    with connect(data) as conn:
        row = _batch_row(conn, str(args.get("batch_id") or ""))
        if not row:
            return _fail("Партия не найдена.", status="UNKNOWN")
        foreign = _owned(row)
        if foreign:
            return _fail(foreign, status="FAILED")
        items = json.loads(row["items_json"])
        jobs = _job_states(conn, items)
        if any(job["status"] in {"DELIVERY_UNKNOWN", "EXECUTING"} for job in jobs):
            return _fail("Есть задание с неизвестной доставкой. Автоматическая отмена и повтор запрещены.", status="DELIVERY_UNKNOWN", sent=False)
        for job in jobs:
            if job["status"] in TERMINAL_SENT:
                continue
            conn.execute("UPDATE jobs SET status='CANCELLED' WHERE id=? AND status NOT IN ('SENT_TO_PRINTER', 'accepted_file', 'owner_verified')", (job["id"],))
        if row["token"]:
            conn.execute(
                "UPDATE print_tokens SET approved_at=NULL, execute_until=NULL, expires_at=? WHERE token=? AND used_at IS NULL",
                ("2000-01-01 00:00:00", row["token"]),
            )
        remaining = _job_states(conn, items)
        if any(job["status"] in TERMINAL_SENT for job in remaining) and any(job["status"] == "CANCELLED" for job in remaining):
            _history_set(conn, row["batch_id"], "PARTIALLY_SENT")
        elif any(job["status"] in TERMINAL_SENT for job in remaining):
            pass
        else:
            _history_set(conn, row["batch_id"], "CANCELLED")
        conn.commit()
        fresh = _batch_row(conn, row["batch_id"])
        jobs = _job_states(conn, items)
    return _ok(**_public_batch(fresh, items, jobs), cancelled=True)


def execute_bound_batch(data: Path, token: str) -> dict | None:
    with connect(data) as conn:
        row = conn.execute("SELECT batch_id FROM print_tokens WHERE token=?", (token,)).fetchone()
    if not row or not (row["batch_id"] if "batch_id" in row.keys() else ""):
        return None
    return print_batch_execute(data, {"print_token": token})


def print_batch_execute(data: Path, args: dict) -> dict:
    from studio.mcpapi import ACTOR
    if args.get("confirmed") is True or any(key in args for key in ("phrase", "code", "confirm_code")):
        return _fail("Флаг и фраза из аргумента инструмента печать не разрешают.", status="AWAITING_CONFIRMATION", sent=False)
    token = str(args.get("print_token") or "")
    if not token and args.get("batch_id"):
        with connect(data) as conn:
            found = _batch_row(conn, str(args.get("batch_id")))
        token = found["token"] if found else ""
    if not token:
        return _fail("Нужен print_token партии.", sent=False)
    with connect(data) as conn:
        permission = conn.execute("SELECT * FROM print_tokens WHERE token=?", (token,)).fetchone()
        if not permission:
            return _fail("Разрешение партии не найдено.", status="UNKNOWN", sent=False)
        batch_id = permission["batch_id"] if "batch_id" in permission.keys() else ""
        batch = _batch_row(conn, batch_id) if batch_id else None
    if not batch:
        return _fail("Это разрешение не является партией.", status="FAILED", sent=False)
    foreign = _owned(batch)
    if foreign:
        return _fail(foreign, status="FAILED", sent=False)
    owner = (permission["client_id"] or "") if "client_id" in permission.keys() else ""
    if owner and owner != (ACTOR.get() or "")[:40]:
        return _fail("Подтверждение относится к другому клиенту.", status="AWAITING_CONFIRMATION", sent=False)
    block = consent_block(permission)
    if not permission["approved_at"]:
        from studio.mcpapi import _public_base
        return _fail(
            "Партия не подтверждена человеком.",
            status="AWAITING_CONFIRMATION",
            confirm_url=f"{_public_base()}/print/confirm/{token}",
            sent=False,
            print_token=token,
        )
    if block in {"review_expired", "execute_expired"}:
        with connect(data) as conn:
            _history_set(conn, batch_id, "EXPIRED")
            conn.commit()
        return _fail("Срок разрешения истёк. Старый токен печать не начинает.", status="EXPIRED", sent=False)
    if permission["payload_hash"] != batch["content_hash"]:
        return _fail("Состав партии не совпал с разрешением.", status="FAILED", sent=False)
    items = json.loads(batch["items_json"])
    with connect(data) as conn:
        for item in items:
            draft = conn.execute("SELECT revision FROM mcp_drafts WHERE id=?", (item["draft_id"],)).fetchone()
            if not draft or int(draft["revision"]) != int(item["revision"]):
                conn.execute(
                    "UPDATE print_tokens SET approved_at=NULL, execute_until=NULL, expires_at=? WHERE token=? AND used_at IS NULL",
                    ("2000-01-01 00:00:00", token),
                )
                _history_set(conn, batch_id, "EXPIRED")
                conn.commit()
                return _fail("Макет изменился после разрешения. Повтор не отправляется.", status="EXPIRED", sent=False)
    fault = os.environ.get("STUDIO_FAULT", "")
    with connect(data) as conn:
        conn.execute("BEGIN IMMEDIATE")
        current = _batch_row(conn, batch_id)
        locked = current["locked_at"] or ""
        cutoff = (datetime.strptime(now(), "%Y-%m-%d %H:%M:%S") - timedelta(seconds=60)).strftime("%Y-%m-%d %H:%M:%S")
        if current["status"] == "EXECUTING" and locked >= cutoff:
            conn.rollback()
            jobs = _job_states(conn, items)
            body = _public_batch(current, items, jobs)
            body["sent"] = False
            body["duplicate"] = True
            body["note"] = "Партия уже исполняется. Второго запуска нет."
            return _ok(**body)
        for item in items:
            for job_id in item.get("job_ids") or []:
                conn.execute(
                    "UPDATE jobs SET status='DELIVERY_UNKNOWN', error=? WHERE id=? AND status='EXECUTING'",
                    ("Исполнение прервалось. Повтор этого экземпляра запрещён.", job_id),
                )
        conn.execute("UPDATE print_batches SET locked_at=? WHERE batch_id=?", (now(), batch_id))
        _history_set(conn, batch_id, "EXECUTING")
        conn.commit()
    order = 0
    for item in items:
        for job_id in item.get("job_ids") or []:
            _send_one(data, job_id, item.get("raster_hash") or "", fault, order)
            order += 1
            if fault == "unknown" and order == 1:
                break
            if fault == "partial" and order == 2:
                break
    _finish_batch(data, batch_id, token)
    with connect(data) as conn:
        fresh = _batch_row(conn, batch_id)
        jobs = _job_states(conn, items)
    sent_any = any(job["status"] in TERMINAL_SENT for job in jobs)
    body = _public_batch(fresh, items, jobs)
    body["sent"] = bool(sent_any and fresh["status"] in {"SENT_TO_PRINTER", "ACCEPTED_FILE"})
    body["physical_confirmation"] = False
    body["note"] = "Передача в файл или очередь не подтверждает выход бумаги. Неопределённые экземпляры сами не печатаются снова."
    return _ok(**body)


def _send_one(data: Path, job_id: str, raster_hash: str, fault: str, order: int) -> None:
    with connect(data) as conn:
        job = conn.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not job:
            return
        status = str(job["status"])
        if status in TERMINAL_SENT or status in {"DELIVERY_UNKNOWN", "CANCELLED", "EXPIRED"}:
            return
        if status == "FAILED":
            error = conn.execute("SELECT error FROM jobs WHERE id=?", (job_id,)).fetchone()["error"] or ""
            if not str(error).startswith("not_sent:"):
                return
        claimed = conn.execute(
            "UPDATE jobs SET status='EXECUTING' WHERE id=? AND status IN ('AWAITING_CONFIRMATION', 'CONFIRMED', 'QUEUED', 'FAILED')",
            (job_id,),
        )
        conn.commit()
        if claimed.rowcount != 1:
            return
    path = data / "spool" / f"{job_id}.tspl"
    file_hash = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
    if file_hash != raster_hash:
        with connect(data) as conn:
            conn.execute("UPDATE jobs SET status='FAILED', error=? WHERE id=?", ("Растр изменился после разрешения.", job_id))
            conn.commit()
        return
    if fault == "unknown" and order == 0:
        with connect(data) as conn:
            conn.execute(
                "UPDATE jobs SET status='DELIVERY_UNKNOWN', error=? WHERE id=?",
                ("Нельзя доказать передачу. Автоповтор запрещён.", job_id),
            )
            conn.commit()
        return
    if fault == "offline":
        with connect(data) as conn:
            conn.execute("UPDATE jobs SET status='FAILED', error=? WHERE id=?", ("not_sent:принтер недоступен", job_id))
            conn.commit()
        return
    if fault == "partial" and order == 1:
        with connect(data) as conn:
            conn.execute("UPDATE jobs SET status='FAILED', error=? WHERE id=?", ("not_sent:обрыв до передачи", job_id))
            conn.commit()
        return
    if not physical_enabled():
        with connect(data) as conn:
            conn.execute("UPDATE jobs SET status='accepted_file', error='' WHERE id=?", (job_id,))
            conn.commit()
        return
    if os.environ.get("STUDIO_LP_IS_TEST") != "1" and not os.path.exists(os.environ.get("USB_NODE", "/dev/usb/lp2")):
        with connect(data) as conn:
            conn.execute("UPDATE jobs SET status='FAILED', error=? WHERE id=?", ("not_sent:USB недоступен", job_id))
            conn.commit()
        return
    try:
        code, detail = submit_raw(path, job_id)
    except Exception:
        with connect(data) as conn:
            conn.execute(
                "UPDATE jobs SET status='DELIVERY_UNKNOWN', error=? WHERE id=?",
                ("Исключение во время передачи. Автоповтор запрещён.", job_id),
            )
            conn.commit()
        return
    with connect(data) as conn:
        if code == 0:
            conn.execute("UPDATE jobs SET status='SENT_TO_PRINTER', error='' WHERE id=?", (job_id,))
        else:
            conn.execute("UPDATE jobs SET status='FAILED', error=? WHERE id=?", ("not_sent:" + detail[:120], job_id))
        conn.commit()


def _finish_batch(data: Path, batch_id: str, token: str) -> None:
    with connect(data) as conn:
        row = _batch_row(conn, batch_id)
        items = json.loads(row["items_json"])
        jobs = _job_states(conn, items)
        statuses = {job["status"] for job in jobs}
        if "DELIVERY_UNKNOWN" in statuses:
            final = "DELIVERY_UNKNOWN"
        elif statuses <= {"accepted_file"}:
            final = "ACCEPTED_FILE"
        elif statuses <= {"SENT_TO_PRINTER", "owner_verified"}:
            final = "SENT_TO_PRINTER"
        elif statuses & TERMINAL_SENT:
            final = "PARTIALLY_SENT"
        elif statuses <= {"FAILED"}:
            final = "FAILED"
        else:
            final = "PARTIALLY_SENT"
        _history_set(conn, batch_id, final)
        sendable = [
            job for job in jobs
            if job["status"] in SENDABLE_STATUSES or (job["status"] == "FAILED" and str(job["error"]).startswith("not_sent:"))
        ]
        if not sendable and "DELIVERY_UNKNOWN" not in statuses:
            conn.execute(
                "UPDATE print_tokens SET used_at=? WHERE token=? AND used_at IS NULL",
                (now(), token),
            )
        conn.execute("UPDATE print_batches SET locked_at=NULL WHERE batch_id=?", (batch_id,))
        conn.commit()


def print_consent_refresh(data: Path, args: dict) -> dict:
    from studio.mcpapi import ACTOR, _public_base
    token = str(args.get("print_token") or "")
    with connect(data) as conn:
        if not token and args.get("batch_id"):
            batch = _batch_row(conn, str(args.get("batch_id")))
            token = batch["token"] if batch else ""
        row = conn.execute("SELECT * FROM print_tokens WHERE token=?", (token,)).fetchone()
        if not row:
            return _fail("Разрешение не найдено.", status="UNKNOWN")
        owner = (row["client_id"] or "") if "client_id" in row.keys() else ""
        if owner and owner != (ACTOR.get() or "")[:40]:
            return _fail("Разрешение относится к другому клиенту.", status="FAILED")
        if row["used_at"]:
            return _fail("Исполненное разрешение не обновляется и повторно не печатает.", status="FAILED", sent=False)
        job_ids = [part for part in str(row["job_ids"] or "").split(",") if part]
        before = list(job_ids)
        conn.execute(
            "UPDATE print_tokens SET approved_at=NULL, execute_until=NULL, expires_at=? WHERE token=? AND used_at IS NULL",
            ("2000-01-01 00:00:00", token),
        )
        for job_id in job_ids:
            conn.execute(
                "UPDATE jobs SET status='AWAITING_CONFIRMATION' WHERE id=? AND status IN ('AWAITING_CONFIRMATION', 'CONFIRMED', 'EXPIRED', 'QUEUED')",
                (job_id,),
            )
        fresh = issue_token(
            conn,
            job_ids,
            row["payload_hash"],
            channel="mcp",
            draft_id=row["draft_id"] or "",
            revision=int(row["revision"] or 0),
            copies=int(row["copies"] or 1),
            printer=row["printer"] or "tsc-te200",
            client_id=ACTOR.get(),
            require_physical=False,
            batch_id=row["batch_id"] or "",
        )
        if row["batch_id"]:
            conn.execute("UPDATE print_batches SET token=? WHERE batch_id=?", (fresh or "", row["batch_id"]))
            _history_set(conn, row["batch_id"], "AWAITING_CONFIRMATION")
        conn.commit()
        expires = conn.execute("SELECT expires_at FROM print_tokens WHERE token=?", (fresh,)).fetchone()["expires_at"] if fresh else ""
    if not fresh:
        return _fail("Новое разрешение не создано.", status="FAILED")
    return _ok(
        status="AWAITING_CONFIRMATION",
        print_token=fresh,
        previous_void=True,
        job_ids=before,
        confirm_url=f"{_public_base()}/print/confirm/{fresh}",
        expires_at=expires,
        review_minutes=review_minutes(),
        note="Прежний токен погашен. Те же задания ждут нового подтверждения. Повторных копий нет.",
        paper_out_confirmed=False,
    )


def _pdf_pages(blob: bytes) -> int:
    from studio.qpdfgate import decide
    decision = decide(blob)
    if decision.code:
        return 0
    return decision.pages


def _reject_pdf(blob: bytes) -> tuple[str | None, str, int]:
    """Return message, machine code and page count from qpdf."""
    from studio.qpdfgate import decide
    decision = decide(blob)
    if decision.code:
        return decision.message, decision.code, 0
    return None, "", decision.pages


def _record_import(conn, doc_id: str, digest: str, title: str, pages: int, client: str, width: int, height: int, print_sha: str, normalized: int) -> None:
    conn.execute(
        """INSERT INTO imported_docs
           (id, sha256, title, kind, pages, client_id, created_at, status, width_mm, height_mm, print_sha256, normalized)
           VALUES (?, ?, ?, 'import', ?, ?, ?, 'stored', ?, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET title=excluded.title, pages=excluded.pages, status='stored',
             width_mm=excluded.width_mm, height_mm=excluded.height_mm, print_sha256=excluded.print_sha256, normalized=excluded.normalized""",
        (doc_id, digest, title[:120], pages, client, now(), width, height, print_sha, normalized),
    )


def document_import(data: Path, args: dict) -> dict:
    from studio.mcpapi import ACTOR
    incoming = _incoming_bytes(data, args)
    if incoming.get("partial"):
        return _ok(status="PARTIAL", received=incoming.get("received"), count=incoming.get("count"), chunk_id=incoming.get("chunk_id"), source="client_bytes", paper_out_confirmed=False)
    if not incoming.get("ok"):
        return _fail(incoming.get("error") or "Файл не принят.", status="FAILED", error_code=incoming.get("code") or "PDF_INVALID")
    blob = incoming["data"]
    produced = _pdf_from_bytes(blob, args)
    if not produced.get("ok"):
        return _fail(produced.get("error") or "Файл не преобразован.", status="FAILED", error_code=produced.get("code") or "PDF_INVALID")
    from studio.qpdfgate import decide
    decision = decide(produced["data"])
    if decision.code or not decision.print_bytes:
        return _fail(decision.message or "PDF отклонён.", status="FAILED", error_code=decision.code or "PDF_INVALID")
    digest = hashlib.sha256(blob).hexdigest()
    print_blob = decision.print_bytes
    print_sha = hashlib.sha256(print_blob).hexdigest()
    normalized = 0 if print_sha == digest else 1
    actor = (ACTOR.get() or "")[:40]
    doc_id = hashlib.sha256(f"{digest}:{actor}".encode()).hexdigest()[:32]
    if not _safe_id(doc_id):
        return _fail("Идентификатор документа отклонён.")
    root = _imports(data)
    original_suffix = ".pdf" if blob.startswith(b"%PDF-") else ".bin"
    blob_path = root / "blobs" / f"{digest}{original_suffix}"
    print_path = root / "blobs" / f"{print_sha}.pdf"
    if blob_path.resolve().parent != (root / "blobs").resolve():
        return _fail("Путь импорта отклонён.")
    blob_path.write_bytes(blob)
    os.chmod(blob_path, 0o640)
    if print_path != blob_path:
        print_path.write_bytes(print_blob)
        os.chmod(print_path, 0o640)
    pages = decision.pages

    # Same input and actor share a document ID. Only clean up this attempt.
    attempt = uuid.uuid4().hex

    def _drop_import_blobs() -> None:
        for partial in (root / "preview").glob(attempt + "-[0-9]*.png"):
            partial.unlink(missing_ok=True)
        with connect(data) as conn:
            used_original = conn.execute(
                "SELECT id FROM imported_docs WHERE sha256=? OR print_sha256=?",
                (digest, digest),
            ).fetchone()
            used_print = None
            if print_sha != digest:
                used_print = conn.execute(
                    "SELECT id FROM imported_docs WHERE sha256=? OR print_sha256=?",
                    (print_sha, print_sha),
                ).fetchone()
        if used_original is None:
            blob_path.unlink(missing_ok=True)
        if print_path != blob_path and used_print is None:
            print_path.unlink(missing_ok=True)

    tool = shutil.which("pdftoppm")
    if not tool:
        _drop_import_blobs()
        return _fail("Предпросмотр PDF на этом компьютере недоступен. Импорт не сохранён.", status="FAILED", error_code="PDF_SANITIZATION_FAILED")
    prefix = root / "preview" / attempt
    try:
        from studio.qpdfgate import render_preview
        render_preview(
            [tool, "-png", "-r", "100", "-f", "1", "-l", str(min(pages, MAX_PAGES)), str(print_path), str(prefix)],
            timeout=40,
        )
    except subprocess.TimeoutExpired:
        _drop_import_blobs()
        return _fail("Разбор страниц PDF превысил время.", status="FAILED", error_code="PDF_RENDER_TIMEOUT")
    except (OSError, subprocess.SubprocessError):
        _drop_import_blobs()
        return _fail("Страницы PDF не разобраны. Файл не сохранён.", status="FAILED", error_code="PDF_SANITIZATION_FAILED")
    written = sorted((root / "preview").glob(attempt + "-[0-9]*.png"))
    if len(written) != pages or not 1 <= pages <= MAX_PAGES:
        _drop_import_blobs()
        for path in written:
            path.unlink(missing_ok=True)
        return _fail("Число страниц предпросмотра не совпало.", status="FAILED", error_code="PDF_SANITIZATION_FAILED")
    renamed = []
    for index, path in enumerate(written, start=1):
        target = root / "preview" / f"{doc_id}-p{index}.png"
        path.replace(target)
        renamed.append(target)
    sample = Image.open(renamed[0])
    width_mm, height_mm = (297, 210) if sample.width > sample.height else (210, 297)
    title = str(args.get("title") or "Импортированный PDF")[:120].replace("/", " ")
    with connect(data) as conn:
        _record_import(conn, doc_id, digest, title, len(renamed), actor, width_mm, height_mm, print_sha, normalized)
        conn.commit()
    return _ok(
        document_id=doc_id,
        status="stored",
        sha256=digest,
        print_sha256=print_sha,
        normalized=bool(normalized),
        pages=len(renamed),
        mime="application/pdf",
        synthetic=True,
        source="client_bytes",
        async_required=False,
        paper_out_confirmed=False,
        note="Импорт синхронный. Оригинал сохранён отдельно от байтов, которые пойдут на печать. Сервер не обращался к внешнему адресу и не открывал ссылки.",
    )


def document_create(data: Path, args: dict) -> dict:
    from studio.mcpapi import ACTOR, FONTS
    text = args.get("text")
    if not isinstance(text, str) or not text.strip():
        return _fail("Нужен текст документа.")
    if len(text) > MAX_TEXT:
        return _fail("Текст длиннее 8000 знаков.")
    images = _render_a4_pages(text, FONTS)
    if isinstance(images, str):
        return _fail(images, status="FAILED")
    raw = io.BytesIO()
    rgb = [page.convert("RGB") for page in images]
    rgb[0].save(raw, format="PDF", save_all=True, append_images=rgb[1:], resolution=120.0)
    blob = raw.getvalue()
    if not blob.startswith(b"%PDF-"):
        return _fail("Страница А4 не собрана.", status="FAILED")
    from studio.qpdfgate import decide
    decision = decide(blob)
    if decision.code or not decision.print_bytes:
        return _fail(decision.message or "Страница А4 не прошла проверку.", status="FAILED", error_code=decision.code or "PDF_INVALID")
    digest = hashlib.sha256(blob).hexdigest()
    print_blob = decision.print_bytes
    print_sha = hashlib.sha256(print_blob).hexdigest()
    actor = (ACTOR.get() or "")[:40]
    doc_id = hashlib.sha256(f"{digest}:{actor}".encode()).hexdigest()[:32]
    root = _imports(data)
    (root / "blobs" / f"{digest}.pdf").write_bytes(blob)
    if print_sha != digest:
        (root / "blobs" / f"{print_sha}.pdf").write_bytes(print_blob)
    for index, image in enumerate(images, start=1):
        image.save(root / "preview" / f"{doc_id}-p{index}.png")
    title = str(args.get("title") or "Документ А4")[:120]
    normalized = 0 if print_sha == digest else 1
    with connect(data) as conn:
        conn.execute(
            """INSERT INTO imported_docs
               (id, sha256, title, kind, pages, client_id, created_at, status, width_mm, height_mm, print_sha256, normalized)
               VALUES (?, ?, ?, 'created', ?, ?, ?, 'stored', 210, 297, ?, ?)
               ON CONFLICT(id) DO NOTHING""",
            (doc_id, digest, title, len(images), actor, now(), print_sha, normalized),
        )
        conn.commit()
    return _ok(
        document_id=doc_id,
        status="stored",
        sha256=digest,
        print_sha256=print_sha,
        normalized=bool(normalized),
        pages=len(images),
        width_mm=210,
        height_mm=297,
        mime="application/pdf",
        synthetic=True,
        source="client_bytes",
        paper_out_confirmed=False,
        note="Чёрно-белая страница А4. Цвет не используется. На печать уходит проверенное представление.",
    )


def _render_a4_pages(text: str, fonts: Path) -> list[Image.Image] | str:
    """Lay out headings, paragraphs, simple tables and page numbers. At most 20 pages."""
    width, height = 992, 1403
    margin = 72
    bottom = height - 72
    body = ImageFont.truetype(str(fonts / "PTSans-Regular.ttf"), 22)
    bold_path = fonts / "PTSans-Bold.ttf"
    heading = ImageFont.truetype(str(bold_path if bold_path.is_file() else fonts / "PTSans-Regular.ttf"), 32)
    small = ImageFont.truetype(str(fonts / "PTSans-Regular.ttf"), 14)
    pages: list[Image.Image] = []
    image = Image.new("L", (width, height), "white")
    draw = ImageDraw.Draw(image)
    y = margin

    def finish() -> str | None:
        nonlocal image, draw, y
        if len(pages) >= 20:
            return "Текст не помещается на 20 страницах А4."
        pages.append(image)
        image = Image.new("L", (width, height), "white")
        draw = ImageDraw.Draw(image)
        y = margin
        return None

    def ensure(need: int) -> str | None:
        nonlocal y
        if y + need <= bottom:
            return None
        return finish()

    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.rstrip()
        if not line.strip():
            y += 16
            if y > bottom:
                stopped = finish()
                if stopped:
                    return stopped
            continue
        if line.startswith("# "):
            stopped = ensure(48)
            if stopped:
                return stopped
            draw.text((margin, y), line[2:][:180], fill=0, font=heading)
            y += 48
            continue
        cells = [cell.strip() for cell in line.split("|")] if line.count("|") >= 1 else []
        if len(cells) >= 2 and all(len(cell) <= 80 for cell in cells):
            stopped = ensure(36)
            if stopped:
                return stopped
            usable = width - margin * 2
            column = usable // len(cells)
            draw.rectangle((margin, y, width - margin, y + 32), outline=0)
            for index, cell in enumerate(cells):
                left = margin + index * column
                draw.line((left, y, left, y + 32), fill=0)
                draw.text((left + 6, y + 6), cell[:40], fill=0, font=body)
            y += 36
            continue
        words = line.split(" ")
        built = ""
        for word in words:
            trial = (built + " " + word).strip()
            if draw.textlength(trial, font=body) > width - margin * 2 and built:
                stopped = ensure(32)
                if stopped:
                    return stopped
                draw.text((margin, y), built, fill=0, font=body)
                y += 32
                built = word
            else:
                built = trial
        stopped = ensure(32)
        if stopped:
            return stopped
        draw.text((margin, y), built, fill=0, font=body)
        y += 32
    pages.append(image)
    for index, page in enumerate(pages, start=1):
        ImageDraw.Draw(page).text((width // 2 - 10, height - 48), str(index), fill=0, font=small)
    return pages


def _incoming_bytes(data: Path, args: dict) -> dict:
    from studio.mcpapi import ACTOR
    if args.get("chunk_id"):
        from studio.chunks import accept_chunk
        return accept_chunk(data, ACTOR.get() or "", args)
    raw = args.get("pdf_base64")
    if not isinstance(raw, str) or not raw.strip():
        raw = args.get("content_base64")
    if not isinstance(raw, str) or not raw.strip():
        return {"ok": False, "code": "PDF_INVALID", "error": "Нужны байты файла. Ссылка не принимается."}
    text = raw.strip()
    if text.lower().startswith(("http://", "https://", "file:", "data:")):
        return {"ok": False, "code": "URL_REJECTED", "error": "Ссылка не принимается. Сервер не забирает файлы сам."}
    try:
        blob = base64.b64decode(text, validate=True)
    except Exception:
        return {"ok": False, "code": "PDF_INVALID", "error": "Содержимое не разбирается."}
    if not blob:
        return {"ok": False, "code": "EMPTY_INPUT", "error": "Файл пуст."}
    return {"ok": True, "partial": False, "data": blob}


def _pdf_from_bytes(blob: bytes, args: dict) -> dict:
    from studio.convert import convert
    from studio.mcpapi import FONTS
    media = args.get("media_type") or args.get("mime") or None
    name = args.get("display_name") if isinstance(args.get("display_name"), str) else None
    converted = convert(blob, filename=name, media_type=media if isinstance(media, str) and media else None)
    if not converted.get("ok"):
        if converted.get("code") != "ISOLATED_CONVERSION_REQUIRED":
            return converted
        from studio.officeconv import execute_office
        office = execute_office(blob, str(converted.get("source_kind") or ""), name or "")
        if not office.get("ok"):
            return office
        return {"ok": True, "data": office["data"]}
    if converted.get("passthrough"):
        return {"ok": True, "data": converted["data"]}
    if converted.get("kind") == "text":
        images = _render_a4_pages(str(converted.get("text") or ""), FONTS)
        if isinstance(images, str):
            return {"ok": False, "code": "INPUT_TOO_LARGE", "error": images}
        raw = io.BytesIO()
        rgb = [page.convert("RGB") for page in images]
        rgb[0].save(raw, format="PDF", save_all=True, append_images=rgb[1:], resolution=120.0)
        return {"ok": True, "data": raw.getvalue()}
    if converted.get("kind") == "image":
        from studio.convert import MAX_IMAGE_PIXELS
        previous_limit = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
        stream = io.BytesIO(converted["data"])
        try:
            image = Image.open(stream)
            image.load()
        except Image.DecompressionBombError:
            return {"ok": False, "code": "IMAGE_TOO_LARGE", "error": "Изображение превышает допустимый размер."}
        finally:
            Image.MAX_IMAGE_PIXELS = previous_limit
        frame = image.convert("RGB")
        raw = io.BytesIO()
        frame.save(raw, format="PDF", resolution=120.0)
        return {"ok": True, "data": raw.getvalue()}
    return {"ok": False, "code": "UNSUPPORTED_FORMAT", "error": "Формат не преобразован в PDF."}


def import_record(data: Path, document_id: str) -> dict | None:
    if not _safe_id(document_id):
        return None
    with connect(data) as conn:
        row = conn.execute("SELECT * FROM imported_docs WHERE id=?", (document_id,)).fetchone()
    if not row or row["status"] != "stored":
        return None
    from studio.mcpapi import ACTOR
    if (row["client_id"] or "") != (ACTOR.get() or "")[:40]:
        return None
    root = _imports(data) / "preview"
    return {
        "id": row["id"],
        "title": row["title"],
        "kind": row["kind"],
        "number": "",
        "date": (row["created_at"] or "")[:10],
        "counterparty": "",
        "pages": int(row["pages"]),
        "synthetic": True,
        "source": "client_bytes",
        "text": "",
        "sha256": row["sha256"],
        "print_sha256": row["print_sha256"] or row["sha256"],
        "normalized": bool(row["normalized"]),
        "width_mm": int(row["width_mm"] or 210),
        "height_mm": int(row["height_mm"] or 297),
        "import_root": str(root),
        "preview_name": f"{row['id']}-p1.png",
    }


def list_imports(data: Path, client_id: str) -> list[dict]:
    with connect(data) as conn:
        rows = conn.execute(
            "SELECT id, title, kind, pages, created_at FROM imported_docs WHERE client_id=? AND status='stored' ORDER BY created_at DESC LIMIT 20",
            ((client_id or "")[:40],),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "title": row["title"],
            "kind": row["kind"],
            "number": "",
            "date": (row["created_at"] or "")[:10],
            "counterparty": "",
            "pages": row["pages"],
            "synthetic": True,
            "source": "client_bytes",
            "text": "",
        }
        for row in rows
    ]


def document_import_status(data: Path, args: dict) -> dict:
    item = import_record(data, str(args.get("document_id") or ""))
    if not item:
        return _fail("Импорт не найден.", status="UNKNOWN")
    return _ok(
        document_id=item["id"],
        status="stored",
        sha256=item["sha256"],
        print_sha256=item.get("print_sha256") or item["sha256"],
        normalized=bool(item.get("normalized")),
        pages=item["pages"],
        async_required=False,
    )


def document_delete(data: Path, args: dict) -> dict:
    from studio.mcpapi import ACTOR
    doc_id = str(args.get("document_id") or "")
    if not _safe_id(doc_id):
        return _fail("Документ не найден.", status="UNKNOWN")
    with connect(data) as conn:
        row = conn.execute("SELECT * FROM imported_docs WHERE id=?", (doc_id,)).fetchone()
        if not row:
            return _fail("Удалять можно только импортированный временный документ.", status="FAILED")
        if (row["client_id"] or "") != (ACTOR.get() or "")[:40]:
            return _fail("Документ относится к другому клиенту.", status="FAILED")
        live = conn.execute(
            "SELECT id, status FROM mcp_docjobs WHERE document_id=? AND status IN ('SENT_TO_PRINTER', 'EXECUTING', 'DELIVERY_UNKNOWN', 'owner_verified')",
            (doc_id,),
        ).fetchone()
        if live:
            return _fail("Документ уже связан с передачей на принтер. Файл не удалён.", status=live["status"])
        conn.execute(
            "UPDATE mcp_docjobs SET status='CANCELLED', expires_at=? WHERE document_id=? AND status IN ('AWAITING_CONFIRMATION', 'CONFIRMED')",
            ("2000-01-01 00:00:00", doc_id),
        )
        digest = row["sha256"]
        print_sha = row["print_sha256"] if "print_sha256" in row.keys() else ""
        conn.execute("DELETE FROM imported_docs WHERE id=?", (doc_id,))
        others = conn.execute("SELECT id FROM imported_docs WHERE sha256=?", (digest,)).fetchone()
        others_print = conn.execute(
            "SELECT id FROM imported_docs WHERE print_sha256=? OR sha256=?",
            (print_sha, print_sha),
        ).fetchone() if print_sha else None
        conn.commit()
    root = _imports(data)
    if not others:
        for suffix in (".pdf", ".bin"):
            blob = root / "blobs" / f"{digest}{suffix}"
            if blob.is_file() and blob.resolve().parent == (root / "blobs").resolve():
                blob.unlink()
    if print_sha and print_sha != digest and not others_print:
        printed = root / "blobs" / f"{print_sha}.pdf"
        if printed.is_file() and printed.resolve().parent == (root / "blobs").resolve():
            printed.unlink()
    for path in (root / "preview").glob(doc_id + "-p*.png"):
        if path.resolve().parent == (root / "preview").resolve():
            path.unlink()
    return _ok(document_id=doc_id, status="DELETED", deleted=True)


ACCEPT_PHRASE = "ПРИНЯТО"
_MODEL_ACCEPT_KEYS = {
    "confirmed", "owner_verified", "phrase", "code", "confirm_code",
    "received", "received_copies", "defect", "paper_out_confirmed",
}
_PAPER_READY = {"sent_to_printer", "accepted_file", "owner_verified"}


def _acceptance(conn, target_id: str) -> dict | None:
    row = conn.execute(
        """SELECT received, expected_copies, defect FROM physical_accepts
           WHERE target_id=? AND used_at IS NOT NULL ORDER BY used_at DESC LIMIT 1""",
        (target_id,),
    ).fetchone()
    if not row or row["received"] is None:
        return None
    received = int(row["received"])
    expected = int(row["expected_copies"])
    return {
        "received": received,
        "expected": expected,
        "partial": received < expected,
        "defect": row["defect"] or "",
    }


def _batch_job_ids(row) -> list[str]:
    try:
        items = json.loads(row["items_json"] or "[]")
    except json.JSONDecodeError:
        return []
    found = []
    for item in items:
        for job_id in item.get("job_ids") or []:
            if job_id not in found:
                found.append(str(job_id))
    return found


def _job_visible(conn, job_id: str) -> bool:
    from studio.mcpapi import ACTOR
    actor = (ACTOR.get() or "")[:40]
    if not actor or not job_id:
        return False
    doc = conn.execute("SELECT client_id FROM mcp_docjobs WHERE id=?", (job_id,)).fetchone()
    if doc:
        return (doc["client_id"] or "") == actor
    job = conn.execute("SELECT user FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not job:
        return False
    for row in conn.execute("SELECT initiator, items_json FROM print_batches"):
        if job_id in _batch_job_ids(row):
            return (row["initiator"] or "") == actor
    token = conn.execute(
        "SELECT client_id, job_ids FROM print_tokens WHERE instr(job_ids, ?) > 0 ORDER BY created_at DESC LIMIT 1",
        (job_id,),
    ).fetchone()
    if token and job_id in str(token["job_ids"] or "").split(",") and (token["client_id"] or ""):
        return token["client_id"] == actor
    # A shared spool user such as "office" is not an owner. Only the caller's own id matches.
    return (job["user"] or "") == actor


def _paper_rows(conn, job_ids: list[str]) -> tuple[list[tuple[str, str, str]], str | None]:
    rows = []
    for job_id in job_ids:
        job = conn.execute("SELECT status, copies FROM jobs WHERE id=?", (job_id,)).fetchone()
        if job:
            status = str(job["status"] or "")
            if status.casefold() not in _PAPER_READY:
                return [], "Приёмка доступна только после передачи в очередь."
            rows.append(("job", job_id, status))
            continue
        doc = conn.execute("SELECT status, copies FROM mcp_docjobs WHERE id=?", (job_id,)).fetchone()
        if not doc:
            return [], "Задание не найдено."
        status = str(doc["status"] or "")
        if status.casefold() not in _PAPER_READY:
            return [], "Приёмка доступна только после передачи в очередь."
        rows.append(("doc", job_id, status))
    return rows, None


def print_physical_confirm(data: Path, args: dict) -> dict:
    """Return a human accept page. This function never sets owner_verified and never prints."""
    if _MODEL_ACCEPT_KEYS.intersection(args):
        return _fail(
            "Приёмку бумаги выставляет только страница оператора. Аргумент инструмента её не подтверждает.",
            status="FAILED",
            sent=False,
            reprinted=False,
            paper_out_confirmed=False,
        )
    job_id = str(args.get("job_id") or "")
    batch_id = str(args.get("batch_id") or "")
    if bool(job_id) == bool(batch_id):
        return _fail("Нужен job_id или batch_id, но не оба.", sent=False, reprinted=False)
    from studio.mcpapi import ACTOR, _public_base
    actor = (ACTOR.get() or "")[:40]
    with connect(data) as conn:
        if batch_id:
            row = _batch_row(conn, batch_id)
            if not row:
                return _fail("Партия не найдена.", status="UNKNOWN", sent=False)
            foreign = _owned(row)
            if foreign:
                return _fail(foreign, status="FAILED", sent=False)
            ids = _batch_job_ids(row)
            expected = int(row["total_copies"] or 0)
            kind = "batch"
            target = batch_id
        else:
            if not _job_visible(conn, job_id):
                return _fail("Задание не найдено.", status="UNKNOWN", sent=False)
            ids = [job_id]
            job = conn.execute("SELECT copies FROM jobs WHERE id=?", (job_id,)).fetchone()
            doc = None if job else conn.execute("SELECT copies FROM mcp_docjobs WHERE id=?", (job_id,)).fetchone()
            if not job and not doc:
                return _fail("Задание не найдено.", status="UNKNOWN", sent=False)
            expected = int((job or doc)["copies"] or 1)
            kind = "doc" if doc else "job"
            target = job_id
        paper, problem = _paper_rows(conn, ids)
        if problem:
            return _fail(problem, status="FAILED", sent=False, reprinted=False)
        if paper and all(status.casefold() == "owner_verified" for _kind, _job, status in paper):
            recorded = _acceptance(conn, target)
            full = not (recorded and recorded["partial"])
            return _ok(
                status="owner_verified",
                job_ids=ids,
                batch_id=batch_id,
                paper_out_confirmed=full,
                partial=bool(recorded and recorded["partial"]),
                reprinted=False,
                sent=False,
                note="Приёмка уже записана страницей оператора. Инструмент её не меняет и ничего не печатает.",
            )
        existing = conn.execute(
            """SELECT token FROM physical_accepts
               WHERE target_kind=? AND target_id=? AND client_id=? AND used_at IS NULL AND expires_at>?
               ORDER BY created_at DESC LIMIT 1""",
            (kind, target, actor, now()),
        ).fetchone()
        token = existing["token"] if existing else uuid.uuid4().hex
        expires = plus_minutes(now(), review_minutes())
        if not existing:
            conn.execute(
                """INSERT INTO physical_accepts
                   (token, target_kind, target_id, job_ids, expected_copies, created_at, expires_at, client_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (token, kind, target, ",".join(ids), expected, now(), expires, actor),
            )
            conn.commit()
        else:
            expires = conn.execute("SELECT expires_at FROM physical_accepts WHERE token=?", (token,)).fetchone()["expires_at"]
    return _ok(
        status="AWAITING_PAPER",
        accept_url=f"{_public_base()}/print/accept/{token}",
        accept_token=token,
        job_ids=ids,
        batch_id=batch_id,
        expected_copies=expected,
        expires_at=expires,
        paper_out_confirmed=False,
        reprinted=False,
        sent=False,
        note="Откройте ссылку и введите фразу «ПРИНЯТО» и число реально вышедших экземпляров. Этот вызов приёмку не записывает и ничего не печатает.",
    )


def apply_physical_accept(data: Path, token: str, phrase: str, received: str, defect: str, operator: str) -> str | None:
    """Record paper-out from the human page. Returns an error, or None when recorded."""
    from studio.store import audit
    if phrase != ACCEPT_PHRASE:
        return "Введите фразу «ПРИНЯТО». Страница сама её не подставляет."
    try:
        count = int(str(received).strip())
    except (TypeError, ValueError):
        return "Укажите число полученных экземпляров."
    if count < 0:
        return "Число экземпляров не может быть отрицательным."
    note = str(defect or "").replace("\n", " ")[:180]
    with connect(data) as conn:
        row = conn.execute("SELECT * FROM physical_accepts WHERE token=?", (token,)).fetchone()
        if not row:
            return "Приёмка не найдена."
        if row["used_at"]:
            return None
        if str(row["expires_at"]) < now():
            return "Срок страницы приёмки истёк. Запросите ссылку снова. Повторной печати нет."
        expected = int(row["expected_copies"] or 0)
        if count == 0:
            audit(conn, operator[:40] or "owner", "job.paper_zero", json.dumps({
                "token": token, "target_id": row["target_id"], "expected": expected, "reprinted": False,
            }, ensure_ascii=False)[:500])
            conn.commit()
            return "Ноль экземпляров не записывается как приёмка. На принтер ничего не отправлено."
        if count > expected:
            return "Получено больше, чем было передано. Запись не сделана, повторной печати нет."
        ids = [part for part in str(row["job_ids"] or "").split(",") if part]
        paper, problem = _paper_rows(conn, ids)
        if problem:
            return problem
        if count < expected:
            if row["target_kind"] == "batch":
                _history_note(conn, row["target_id"], f"Приёмка бумаги частично: {count} из {expected}.")
            conn.execute(
                "UPDATE physical_accepts SET used_at=?, received=?, defect=? WHERE token=? AND used_at IS NULL",
                (now(), count, note, token),
            )
            audit(conn, operator[:40] or "owner", "job.owner_verified", json.dumps({
                "target_kind": row["target_kind"],
                "target_id": row["target_id"],
                "job_ids": ids,
                "received": count,
                "expected": expected,
                "partial": True,
                "defect": note,
                "source": "studio-page",
                "reprinted": False,
                "jobs_unchanged": True,
            }, ensure_ascii=False)[:500])
            conn.commit()
            return None
        for kind, job_id, status in paper:
            if status.casefold() == "owner_verified":
                continue
            if kind == "job":
                current = conn.execute(
                    "UPDATE jobs SET status='owner_verified' WHERE id=? AND status=?",
                    (job_id, status),
                )
            else:
                current = conn.execute(
                    "UPDATE mcp_docjobs SET status='owner_verified' WHERE id=? AND status=?",
                    (job_id, status),
                )
            if current.rowcount != 1:
                conn.rollback()
                return "Статус приёмки не записан. Повторной печати нет."
        if row["target_kind"] == "batch":
            partial = "частично" if count < expected else "полностью"
            _history_note(conn, row["target_id"], f"Приёмка бумаги {partial}: {count} из {expected}.")
        conn.execute(
            "UPDATE physical_accepts SET used_at=?, received=?, defect=? WHERE token=? AND used_at IS NULL",
            (now(), count, note, token),
        )
        audit(conn, operator[:40] or "owner", "job.owner_verified", json.dumps({
            "target_kind": row["target_kind"],
            "target_id": row["target_id"],
            "job_ids": ids,
            "received": count,
            "expected": expected,
            "partial": count < expected,
            "defect": note,
            "source": "studio-page",
            "reprinted": False,
        }, ensure_ascii=False)[:500])
        conn.commit()
    return None
