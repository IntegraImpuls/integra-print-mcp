"""One recorded roll for the studio and for Integra Print MCP.

The value is the owner's statement of which roll is loaded. It is not a
reading from the printer's gap sensor. A layout size never writes this file.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from engine.formats import get_format
from studio.store import audit, connect

DEFAULT_MEDIA_ID = "THERMO-ECO-75x120"
QUEUES = ("TSC-TE200", "TSC-TE200-RAW")


class RollWriteError(RuntimeError):
    pass


class RollBusy(RuntimeError):
    pass


def state_path() -> Path | None:
    raw = os.environ.get("STUDIO_MEDIA_STATE", "").strip()
    return Path(raw) if raw else None


def read_installed(data: Path) -> str:
    path = state_path()
    if path is not None:
        try:
            payload = json.loads(path.read_text())
            media_id = payload.get("installed_media_id") if isinstance(payload, dict) else None
            if get_format(media_id):
                return media_id
        except (OSError, json.JSONDecodeError, TypeError):
            pass
    roll = data / "roll.json"
    if roll.is_file():
        try:
            media_id = json.loads(roll.read_text()).get("media_id")
            if get_format(media_id):
                return media_id
        except (OSError, json.JSONDecodeError, TypeError, AttributeError):
            pass
    return DEFAULT_MEDIA_ID


def te200_queue_busy() -> str:
    """Name of a TE200 queue that still lists a job. A missing lpstat is idle.

    The check is read-only. It does not cancel a job that has already been sent.
    """
    if os.environ.get("STUDIO_MEDIA_QUEUE_CHECK", "1") == "0":
        return ""
    for queue in QUEUES:
        try:
            proc = subprocess.run(
                ["lpstat", "-o", queue],
                capture_output=True, text=True, timeout=5, check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if any(line.strip() for line in (proc.stdout or "").splitlines()):
            return queue
    return ""


def _atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.parent / (path.name + ".tmp")
    temporary.write_text(text)
    if path.exists():
        os.chmod(temporary, path.stat().st_mode & 0o777)
    os.replace(temporary, path)


def write_installed(data: Path, media_id: str) -> None:
    if not get_format(media_id):
        raise RollWriteError("Неизвестный рулон.")
    path = state_path()
    if path is not None:
        payload: dict
        if path.exists():
            try:
                loaded = json.loads(path.read_text())
            except (OSError, json.JSONDecodeError) as exc:
                raise RollWriteError("Файл записанного рулона не прочитан. Состояние не изменено.") from exc
            if not isinstance(loaded, dict):
                raise RollWriteError("Файл записанного рулона повреждён. Состояние не изменено.")
            payload = loaded
        else:
            payload = {}
        payload["installed_media_id"] = media_id
        try:
            _atomic(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        except OSError as exc:
            raise RollWriteError("Записанный рулон не сохранён.") from exc
    try:
        _atomic(data / "roll.json", json.dumps({"media_id": media_id}, ensure_ascii=False))
    except OSError as exc:
        raise RollWriteError("Копия рулона в студии не сохранена.") from exc


def void_incompatible_tokens(conn, media_id: str) -> int:
    """Expire unused label permissions whose job size does not match the new roll.

    Used permissions and job rows are left as they are. A job already sent to
    the printer is not cancelled here.
    """
    rows = conn.execute(
        "SELECT token, job_ids FROM print_tokens WHERE used_at IS NULL"
    ).fetchall()
    voided = 0
    for row in rows:
        job_ids = [part for part in str(row["job_ids"] or "").split(",") if part]
        incompatible = False
        for job_id in job_ids:
            job = conn.execute("SELECT media_id FROM jobs WHERE id=?", (job_id,)).fetchone()
            if job and job["media_id"] and job["media_id"] != media_id:
                incompatible = True
                break
        if not incompatible:
            continue
        current = conn.execute(
            "UPDATE print_tokens SET approved_at=NULL, expires_at=? WHERE token=? AND used_at IS NULL",
            ("2000-01-01 00:00:00", row["token"]),
        )
        voided += current.rowcount
    return voided


def record_installed(data: Path, media_id: str, actor: str, action: str) -> dict:
    if not get_format(media_id):
        raise RollWriteError("Неизвестный рулон.")
    busy = te200_queue_busy()
    if busy:
        raise RollBusy(
            "Смена записанного рулона недоступна: в очереди "
            + busy
            + " есть задание. Оно не отменено."
        )
    previous = read_installed(data)
    write_installed(data, media_id)
    with connect(data) as conn:
        voided = void_incompatible_tokens(conn, media_id) if previous != media_id else 0
        audit(conn, (actor or "studio")[:80], action, json.dumps({
            "previous": previous,
            "installed_media_id": media_id,
            "source": "owner-message",
            "sensor_measured": False,
            "sent_to_printer": False,
            "voided_permissions": voided,
        }, ensure_ascii=False))
        conn.commit()
    return {
        "previous_media_id": previous,
        "installed_media_id": media_id,
        "changed": previous != media_id,
        "voided_permissions": voided,
    }
