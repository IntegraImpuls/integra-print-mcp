"""SQLite store for shared templates, drafts, assets and file-queue jobs."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

MSK = ZoneInfo("Europe/Moscow")


def now() -> str:
    return datetime.now(MSK).strftime("%Y-%m-%d %H:%M:%S")


def connect(data: Path) -> sqlite3.Connection:
    data.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(data / "studio.db", timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS templates (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            media_id TEXT NOT NULL,
            category TEXT,
            favorite INTEGER NOT NULL DEFAULT 0,
            deleted_at TEXT,
            payload TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 1,
            created_by TEXT,
            updated_by TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS template_versions (
            id TEXT PRIMARY KEY,
            template_id TEXT NOT NULL,
            payload TEXT NOT NULL,
            saved_by TEXT,
            saved_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS drafts (
            user TEXT NOT NULL,
            template_id TEXT NOT NULL,
            payload TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user, template_id)
        );
        CREATE TABLE IF NOT EXISTS assets (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            mime TEXT,
            filename TEXT NOT NULL,
            created_by TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            user TEXT,
            template_id TEXT,
            template_name TEXT,
            media_id TEXT,
            copies INTEGER NOT NULL,
            status TEXT NOT NULL,
            error TEXT,
            payload TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS maps (
            id TEXT PRIMARY KEY,
            template_id TEXT,
            name TEXT,
            payload TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            at TEXT NOT NULL,
            user TEXT,
            action TEXT NOT NULL,
            detail TEXT
        );
        CREATE TABLE IF NOT EXISTS prepare_keys (
            user TEXT NOT NULL,
            client_key TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user, client_key)
        );
        CREATE TABLE IF NOT EXISTS print_tokens (
            token TEXT PRIMARY KEY,
            job_ids TEXT NOT NULL,
            payload_hash TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT
        );
        CREATE TABLE IF NOT EXISTS mcp_drafts (
            id TEXT PRIMARY KEY,
            revision INTEGER NOT NULL,
            document TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS mcp_idem (
            key TEXT PRIMARY KEY,
            tool TEXT NOT NULL,
            request_hash TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS mcp_docjobs (
            id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            pages TEXT NOT NULL,
            copies INTEGER NOT NULL,
            printer TEXT NOT NULL,
            payload_hash TEXT NOT NULL,
            status TEXT NOT NULL,
            approved_at TEXT,
            used_at TEXT,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            error TEXT
        );
        CREATE TABLE IF NOT EXISTS mcp_ops (
            id TEXT PRIMARY KEY,
            at TEXT NOT NULL,
            client_id TEXT,
            tool TEXT,
            ok INTEGER NOT NULL,
            detail TEXT
        );
        """
    )
    columns = {row[1] for row in conn.execute("PRAGMA table_info(print_tokens)")}
    if "channel" not in columns:
        conn.execute("ALTER TABLE print_tokens ADD COLUMN channel TEXT NOT NULL DEFAULT 'web'")
    if "approved_at" not in columns:
        conn.execute("ALTER TABLE print_tokens ADD COLUMN approved_at TEXT")
    for name, ddl in (
        ("draft_id", "ALTER TABLE print_tokens ADD COLUMN draft_id TEXT NOT NULL DEFAULT ''"),
        ("revision", "ALTER TABLE print_tokens ADD COLUMN revision INTEGER NOT NULL DEFAULT 0"),
        ("copies", "ALTER TABLE print_tokens ADD COLUMN copies INTEGER NOT NULL DEFAULT 1"),
        ("printer", "ALTER TABLE print_tokens ADD COLUMN printer TEXT NOT NULL DEFAULT 'tsc-te200'"),
        ("confirm_code", "ALTER TABLE print_tokens ADD COLUMN confirm_code TEXT NOT NULL DEFAULT ''"),
        ("client_id", "ALTER TABLE print_tokens ADD COLUMN client_id TEXT NOT NULL DEFAULT ''"),
        ("execute_until", "ALTER TABLE print_tokens ADD COLUMN execute_until TEXT"),
        ("batch_id", "ALTER TABLE print_tokens ADD COLUMN batch_id TEXT NOT NULL DEFAULT ''"),
    ):
        if name not in columns:
            conn.execute(ddl)
    doc_columns = {row[1] for row in conn.execute("PRAGMA table_info(mcp_docjobs)")}
    for name, ddl in (
        ("confirm_code", "ALTER TABLE mcp_docjobs ADD COLUMN confirm_code TEXT NOT NULL DEFAULT ''"),
        ("client_id", "ALTER TABLE mcp_docjobs ADD COLUMN client_id TEXT NOT NULL DEFAULT ''"),
        ("execute_until", "ALTER TABLE mcp_docjobs ADD COLUMN execute_until TEXT"),
    ):
        if name not in doc_columns:
            conn.execute(ddl)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS print_batches (
            batch_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            initiator TEXT NOT NULL,
            created_at TEXT NOT NULL,
            printer TEXT NOT NULL,
            media_id TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            status TEXT NOT NULL,
            token TEXT NOT NULL DEFAULT '',
            items_json TEXT NOT NULL,
            total_copies INTEGER NOT NULL,
            history_json TEXT NOT NULL,
            idempotency_key TEXT NOT NULL DEFAULT '',
            locked_at TEXT
        );
        CREATE TABLE IF NOT EXISTS imported_docs (
            id TEXT PRIMARY KEY,
            sha256 TEXT NOT NULL,
            title TEXT NOT NULL,
            kind TEXT NOT NULL,
            pages INTEGER NOT NULL,
            client_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL,
            width_mm INTEGER NOT NULL DEFAULT 210,
            height_mm INTEGER NOT NULL DEFAULT 297,
            print_sha256 TEXT NOT NULL DEFAULT '',
            normalized INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS physical_accepts (
            token TEXT PRIMARY KEY,
            target_kind TEXT NOT NULL,
            target_id TEXT NOT NULL,
            job_ids TEXT NOT NULL,
            expected_copies INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT,
            client_id TEXT NOT NULL DEFAULT '',
            received INTEGER,
            defect TEXT NOT NULL DEFAULT ''
        );
        """
    )
    imported = {row[1] for row in conn.execute("PRAGMA table_info(imported_docs)")}
    for name, ddl in (
        ("print_sha256", "ALTER TABLE imported_docs ADD COLUMN print_sha256 TEXT NOT NULL DEFAULT ''"),
        ("normalized", "ALTER TABLE imported_docs ADD COLUMN normalized INTEGER NOT NULL DEFAULT 0"),
    ):
        if name not in imported:
            conn.execute(ddl)
    return conn


def audit(conn, user: str, action: str, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO audit (at, user, action, detail) VALUES (?, ?, ?, ?)",
        (now(), user, action, detail[:500]),
    )


def save_template(conn, doc: dict, user: str, template_id: str | None = None, if_revision: int | None = None) -> dict:
    payload = json.dumps(doc, ensure_ascii=False)
    stamp = now()
    if template_id:
        row = conn.execute("SELECT revision, deleted_at FROM templates WHERE id = ?", (template_id,)).fetchone()
        if not row or row["deleted_at"]:
            raise KeyError("template")
        if if_revision is not None and int(row["revision"]) != int(if_revision):
            raise RuntimeError("revision")
        revision = int(row["revision"]) + 1
        conn.execute(
            """UPDATE templates SET name=?, media_id=?, category=?, payload=?, revision=?, updated_by=?, updated_at=?
               WHERE id=?""",
            (doc["name"], doc["media_id"], doc.get("category") or "", payload, revision, user, stamp, template_id),
        )
    else:
        template_id = uuid.uuid4().hex
        revision = 1
        conn.execute(
            """INSERT INTO templates
               (id, name, media_id, category, payload, revision, created_by, updated_by, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?)""",
            (template_id, doc["name"], doc["media_id"], doc.get("category") or "", payload, user, user, stamp, stamp),
        )
    version_id = uuid.uuid4().hex
    conn.execute(
        "INSERT INTO template_versions (id, template_id, payload, saved_by, saved_at) VALUES (?, ?, ?, ?, ?)",
        (version_id, template_id, payload, user, stamp),
    )
    audit(conn, user, "template.save", template_id)
    conn.commit()
    return {"id": template_id, "revision": revision, "version_id": version_id}


def list_templates(conn, include_deleted: bool = False) -> list[dict]:
    sql = """SELECT id, name, media_id, category, favorite, deleted_at, revision,
                    created_by, updated_by, created_at, updated_at, payload FROM templates"""
    if not include_deleted:
        sql += " WHERE deleted_at IS NULL"
    sql += " ORDER BY updated_at DESC"
    from studio.model import layout_empty

    rows = []
    for row in conn.execute(sql):
        item = dict(row)
        payload = json.loads(item.pop("payload"))
        item["empty"] = layout_empty(payload)
        name = item.get("name") or ""
        item["archive"] = bool(item["empty"] or item.get("category") == "пусто" or name.startswith("PHASE"))
        rows.append(item)
    return rows


def get_template(conn, template_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["document"] = json.loads(item.pop("payload"))
    return item


def add_job(conn, user: str, doc: dict, copies: int, status: str, error: str = "", template_id: str = "") -> str:
    job_id = uuid.uuid4().hex
    conn.execute(
        """INSERT INTO jobs (id, created_at, user, template_id, template_name, media_id, copies, status, error, payload)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (job_id, now(), user, template_id, doc.get("name") or "", doc.get("media_id") or "", copies, status, error, json.dumps(doc, ensure_ascii=False)),
    )
    audit(conn, user, "job." + status, job_id)
    conn.commit()
    return job_id
