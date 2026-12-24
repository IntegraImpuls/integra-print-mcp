"""Print gate. File transport never calls CUPS. Cups transport submits only
after a one-time token and uses STUDIO_ENGINE when that directory is set."""
from __future__ import annotations

import hashlib
import hmac
import importlib.util
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from engine.formats import get_format
from studio.model import layout_empty
from studio.store import now

MSK_FMT = "%Y-%m-%d %H:%M:%S"


def review_minutes() -> int:
    """How long a person has to read one confirmation. Twenty minutes covers one batch page."""
    raw = os.environ.get("PRINT_CONSENT_TTL_MINUTES", "20")
    try:
        value = int(str(raw).strip())
    except ValueError:
        value = 20
    return max(5, min(30, value))


def grace_minutes() -> int:
    """How long a confirmed job may be sent. Starts at approval and is not renewed."""
    raw = os.environ.get("PRINT_EXECUTE_GRACE_MINUTES", "10")
    try:
        value = int(str(raw).strip())
    except ValueError:
        value = 10
    return max(1, min(30, value))


def plus_minutes(stamp: str, minutes: int) -> str:
    return (datetime.strptime(stamp, MSK_FMT) + timedelta(minutes=minutes)).strftime(MSK_FMT)


def consent_block(row) -> str | None:
    """None means the permission may still be confirmed or executed. Used permissions stay used."""
    keys = set(row.keys())
    if row["used_at"]:
        return "used"
    approved = row["approved_at"] if "approved_at" in keys else None
    until = row["execute_until"] if "execute_until" in keys else None
    expires = row["expires_at"]
    stamp = now()
    if approved:
        gate = until or expires
        if gate < stamp:
            return "execute_expired"
        return None
    if expires < stamp:
        return "review_expired"
    return None


def transport() -> str:
    value = os.environ.get("STUDIO_TRANSPORT", "file")
    return value if value in {"file", "cups"} else "file"


def physical_enabled() -> bool:
    return transport() == "cups"


def readiness(doc: dict, errors: list[str], report: dict, recorded_roll: str) -> dict:
    fmt = get_format(doc.get("media_id"))
    roll_fmt = get_format(recorded_roll)
    empty = layout_empty(doc)
    layout_ok = not report.get("errors") and not errors
    roll_match = doc.get("media_id") == recorded_roll
    print_ready = bool(layout_ok and roll_match and not empty)
    if not layout_ok:
        block = "layout"
    elif empty:
        block = "empty"
    elif not roll_match:
        block = "roll"
    else:
        block = None
    return {
        "layout_ok": layout_ok,
        "empty": empty,
        "roll_match": roll_match,
        "print_ready": print_ready,
        "print_block": block,
        "edit_allowed": True,
        "roll": recorded_roll,
        "roll_title": roll_fmt["short_ru"] if roll_fmt else recorded_roll,
        "media_id": doc.get("media_id"),
        "media_title": fmt["short_ru"] if fmt else doc.get("media_id"),
    }


def load_builders():
    """Use STUDIO_ENGINE/tspl.py when set. Otherwise use the bundled engine.
    Cups mode without STUDIO_ENGINE is refused unless STUDIO_LP_IS_TEST=1."""
    engine = os.environ.get("STUDIO_ENGINE", "").strip()
    if engine:
        root = Path(engine)
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        spec = importlib.util.spec_from_file_location("integra_print_tspl", root / "tspl.py")
        if spec is None or spec.loader is None:
            raise RuntimeError("Проверенный модуль TSPL не открылся.")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.build_label_job, module.bitmap_to_image
    if physical_enabled() and os.environ.get("STUDIO_LP_IS_TEST") != "1":
        raise RuntimeError("Физическая печать выключена: не указан проверенный модуль TSPL.")
    from engine.tspl import bitmap_to_image, build_label_job
    return build_label_job, bitmap_to_image


def issue_token(
    conn,
    job_ids: list[str],
    payload_hash: str,
    channel: str = "web",
    draft_id: str = "",
    revision: int = 0,
    copies: int = 1,
    printer: str = "tsc-te200",
    client_id: str = "",
    require_physical: bool = True,
    batch_id: str = "",
) -> str | None:
    if not job_ids or (require_physical and not physical_enabled()):
        return None
    import secrets
    token = secrets.token_urlsafe(24)
    stamp = now()
    expires = plus_minutes(stamp, review_minutes())
    if expires <= stamp:
        return None
    lane = channel if channel in {"web", "mcp"} else "web"
    device = printer if printer in {"tsc-te200", "canon-mp495"} else "tsc-te200"
    # A chat job gets its own code. The shared phrase no longer approves it.
    code = secrets.token_hex(4) if lane == "mcp" else ""
    actor = (client_id or "")[:40] if lane == "mcp" else ""
    conn.execute(
        """INSERT INTO print_tokens
           (token, job_ids, payload_hash, created_at, expires_at, channel, draft_id, revision, copies, printer, confirm_code, client_id, batch_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (token, ",".join(job_ids), payload_hash, stamp, expires, lane, draft_id[:40], int(revision or 0), int(copies or 1), device, code, actor, (batch_id or "")[:40]),
    )
    conn.commit()
    return token


def claim_token(conn, token: str, phrase: str) -> tuple[list[str], str] | str:
    if phrase != "ПЕЧАТАТЬ":
        return "Нужна фраза «ПЕЧАТАТЬ» для этого задания. Флаг подтверждения сам по себе печать не разрешает."
    row = conn.execute("SELECT * FROM print_tokens WHERE token=?", (token or "",)).fetchone()
    if not row:
        return "Разрешение на печать не найдено."
    block = consent_block(row)
    if block == "used":
        return "Это разрешение уже использовано. Повторная отправка заблокирована."
    if (row["channel"] or "web") == "mcp" and not row["approved_at"]:
        return "Это задание MCP. Его подтверждает только страница по VPN, не аргумент инструмента."
    if block == "review_expired":
        return "Срок разрешения истёк. Подготовьте задание ещё раз."
    if block == "execute_expired":
        return "Срок между подтверждением и печатью истёк. Нужно новое подтверждение."
    cur = conn.execute("UPDATE print_tokens SET used_at=? WHERE token=? AND used_at IS NULL", (now(), token))
    if cur.rowcount != 1:
        return "Это разрешение уже использовано."
    conn.commit()
    return row["job_ids"].split(","), row["payload_hash"]


def _phrase_matches(row, phrase: str) -> str | None:
    code = (row["confirm_code"] or "") if "confirm_code" in row.keys() else ""
    if code:
        if not phrase or not hmac.compare_digest(hashlib.sha256(phrase.encode()).digest(), hashlib.sha256(code.encode()).digest()):
            return "Код этого задания не совпал. Общая фраза больше не подтверждает чат."
        return None
    if phrase != "ПЕЧАТАТЬ":
        return "Введите фразу «ПЕЧАТАТЬ». Страница сама её не подставляет."
    return None


def approve_token(conn, token: str, phrase: str) -> str | None:
    """Record a human confirmation from the VPN page. This does not submit a job."""
    row = conn.execute("SELECT * FROM print_tokens WHERE token=?", (token or "",)).fetchone()
    if not row:
        return "Разрешение на печать не найдено."
    mismatch = _phrase_matches(row, phrase)
    if mismatch:
        return mismatch
    if (row["channel"] or "web") != "mcp":
        return "Эта страница подтверждает только задание из чата. Печать из студии остаётся в окне подготовки."
    if row["used_at"]:
        return "Это разрешение уже использовано."
    if row["expires_at"] < now():
        return "Срок разрешения истёк. Подготовьте задание ещё раз."
    return stamp_approval(conn, token)


def stamp_approval(conn, token: str) -> str | None:
    """Record human approval and open the execute window. This does not submit a job."""
    row = conn.execute("SELECT * FROM print_tokens WHERE token=?", (token or "",)).fetchone()
    if not row:
        return "Разрешение на печать не найдено."
    block = consent_block(row)
    if block == "used":
        return "Это разрешение уже использовано."
    if block in {"review_expired", "execute_expired"}:
        return "Срок разрешения истёк. Подготовьте задание ещё раз."
    if row["approved_at"]:
        return None
    stamp = now()
    until = plus_minutes(stamp, grace_minutes())
    cur = conn.execute(
        "UPDATE print_tokens SET approved_at=?, execute_until=? WHERE token=? AND approved_at IS NULL AND used_at IS NULL",
        (stamp, until, token),
    )
    if cur.rowcount != 1:
        return "Подтверждение не записано."
    for job_id in [item for item in str(row["job_ids"] or "").split(",") if item]:
        conn.execute(
            "UPDATE jobs SET status=? WHERE id=? AND status='AWAITING_CONFIRMATION'",
            ("CONFIRMED", job_id),
        )
    batch_id = row["batch_id"] if "batch_id" in row.keys() else ""
    if batch_id:
        conn.execute(
            "UPDATE print_batches SET status=? WHERE batch_id=? AND status='AWAITING_CONFIRMATION'",
            ("CONFIRMED", batch_id),
        )
    conn.commit()
    return None


def void_draft_tokens(conn, draft_id: str) -> int:
    if not draft_id:
        return 0
    rows = conn.execute(
        "SELECT job_ids FROM print_tokens WHERE draft_id=? AND used_at IS NULL",
        (draft_id,),
    ).fetchall()
    cur = conn.execute(
        "UPDATE print_tokens SET approved_at=NULL, execute_until=NULL, expires_at=? WHERE draft_id=? AND used_at IS NULL",
        ("2000-01-01 00:00:00", draft_id),
    )
    for row in rows:
        for job_id in [item for item in str(row["job_ids"] or "").split(",") if item]:
            conn.execute(
                "UPDATE jobs SET status=? WHERE id=? AND status IN ('AWAITING_CONFIRMATION', 'CONFIRMED', 'QUEUED')",
                ("EXPIRED", job_id),
            )
    from studio.enhance import void_batches_for_draft
    void_batches_for_draft(conn, draft_id)
    conn.commit()
    return cur.rowcount


def raster_hash(image) -> str:
    return hashlib.sha256(image.tobytes()).hexdigest()


def submit_raw(path: Path, title: str) -> tuple[int, str]:
    if not physical_enabled():
        raise RuntimeError("Файловый транспорт не отправляет задание в CUPS.")
    program = os.environ.get("STUDIO_LP", "/usr/bin/lp")
    queue = os.environ.get("CUPS_RAW", "TSC-TE200-RAW")
    proc = subprocess.run(
        [program, "-d", queue, "-o", "raw", "-t", title, str(path)],
        capture_output=True, text=True, timeout=20, check=False,
    )
    detail = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, detail.strip()[:240]


def _lpstat(queue: str) -> str:
    try:
        proc = subprocess.run(["lpstat", "-p", queue], capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return (proc.stdout or proc.stderr or "").strip()


def printer_status(recorded_roll: str) -> dict:
    if not physical_enabled():
        return {
            "connected": False,
            "label": "Нет связи с принтером",
            "message": "В тестовой версии нет связи с принтером. Готовность устройства не показывается.",
            "queue_message": "Физическая печать отключена.",
            "canon": None,
        }
    usb = os.path.exists(os.environ.get("USB_NODE", "/dev/usb/lp2"))
    raw = _lpstat(os.environ.get("CUPS_RAW", "TSC-TE200-RAW"))
    enabled = "is idle" in raw or "is printing" in raw or "enabled since" in raw
    disabled = "disabled" in raw
    canon_raw = _lpstat("Canon-MP495")
    canon_up = "disabled" not in canon_raw and bool(canon_raw)
    roll = get_format(recorded_roll)
    title = roll["short_ru"] if roll else recorded_roll
    if not usb:
        message = "TSC TE200 не виден на USB. Печать этикеток заблокирована, очередь не менялась."
        label = "TE200 не на USB"
        connected = False
    elif disabled or not enabled:
        message = "Очередь TSC-TE200-RAW не принимает задания. " + raw[:160]
        label = "Очередь выключена"
        connected = False
    else:
        message = f"TSC TE200 на связи. Записанный рулон: {title}. Передача в очередь не означает, что этикетка вышла."
        label = "TE200 на связи"
        connected = True
    canon_message = "Canon MP495: чёрная сетевая печать принята. Цветная печать неисправна. Настройки и картриджи не менялись."
    if not canon_up:
        canon_message = "Очередь Canon-MP495 не активна. " + canon_message
    return {
        "connected": connected,
        "label": label,
        "message": message,
        "queue_message": "Печать только после отдельного подтверждения. Повтор сам не отправляется.",
        "usb": usb,
        "cups_raw": raw[:180],
        "canon": {"queue": "Canon-MP495", "enabled": canon_up, "color": "DEGRADED", "message": canon_message},
    }
