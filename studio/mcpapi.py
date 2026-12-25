"""Shared print operations for the studio and Integra Print MCP.

The MCP process calls these functions. It does not build TSPL itself and it does
not treat a model argument as permission to print.
"""
from __future__ import annotations

import contextvars
import hashlib
import hmac
import io
import json
import os
import secrets
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

from engine.formats import get_format, profile_for
from studio.layout_ops import (
    apply_style,
    align_objects,
    center_objects,
    distribute_objects,
    layout_spec,
    move_object,
    overlaps,
    stack_lines,
    text_object,
    unsupported,
    OP_FIELDS,
    _targets,
)
from studio.model import blank_document, layout_empty, new_id, validate_document
from studio.printflow import (
    approve_token,
    claim_token,
    issue_token,
    load_builders,
    now,
    physical_enabled,
    printer_status,
    readiness,
    submit_raw,
    transport,
    void_draft_tokens,
)
from studio.render import render_document
from studio.rollstate import RollBusy, RollWriteError, read_installed, record_installed
from studio.store import add_job, connect, get_template, list_templates, save_template

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "static" / "fonts"
BANNED = {"path", "url", "uri", "file", "filename", "tspl", "command", "cups", "shell"}
ACTOR = contextvars.ContextVar("print_mcp_actor", default="")
PRINTERS = ("tsc-te200", "canon-mp495")
MEDIA = {
    "100x50": "THERMO-ECO-100x50",
    "100×50": "THERMO-ECO-100x50",
    "THERMO-ECO-100x50": "THERMO-ECO-100x50",
    "75x120": "THERMO-ECO-75x120",
    "75×120": "THERMO-ECO-75x120",
    "THERMO-ECO-75x120": "THERMO-ECO-75x120",
}
SCOPES = {
    "printers_list": "printers.read",
    "printer_status": "printers.read",
    "printer_capabilities": "printers.read",
    "media_status": "printers.read",
    "media_set": "labels.prepare",
    "consumables_status": "printers.read",
    "templates_list": "templates.read",
    "template_get": "templates.read",
    "template_preview": "templates.read",
    "template_create": "templates.write",
    "template_update": "templates.write",
    "label_create": "labels.prepare",
    "label_update": "labels.prepare",
    "label_preview": "labels.prepare",
    "label_validate": "labels.prepare",
    "label_batch_prepare": "labels.prepare",
    "label_layout": "labels.prepare",
    "document_search": "documents.search",
    "document_get_metadata": "documents.search",
    "document_preview": "documents.preview",
    "document_prepare": "print.prepare",
    "print_prepare": "print.prepare",
    "print_execute": "print.execute",
    "print_status": "print.prepare",
    "print_cancel": "print.cancel",
    "print_history": "printers.read",
    "document_import": "documents.preview",
    "document_create": "documents.preview",
    "document_delete": "documents.preview",
    "document_import_status": "documents.search",
    "print_batch_create": "labels.prepare",
    "print_batch_preview": "labels.prepare",
    "print_batch_prepare": "print.prepare",
    "print_batch_execute": "print.execute",
    "print_batch_status": "print.prepare",
    "print_batch_cancel": "print.cancel",
    "print_batch_list": "printers.read",
    "print_consent_refresh": "print.prepare",
    "print_physical_confirm": "print.prepare",
}


def data_dir() -> Path:
    raw = os.environ.get("STUDIO_DATA", "").strip()
    return Path(raw) if raw else ROOT / "var"


def _boot(data: Path) -> None:
    from studio.web import _bootstrap
    _bootstrap(data)


def _op() -> str:
    return uuid.uuid4().hex


def _fail(message: str, **extra) -> dict:
    body = {"ok": False, "error": message, "operation_id": _op()}
    body.update(extra)
    return body


def _ok(**extra) -> dict:
    body = {"ok": True, "operation_id": _op()}
    body.update(extra)
    return body


def _banned(args: dict) -> str | None:
    found = BANNED.intersection(args or {})
    if found:
        return "Параметр не принимается: " + ", ".join(sorted(found)) + ". Нужен идентификатор ресурса сервера."
    return None


def _media(value: str) -> str | None:
    return MEDIA.get(str(value or "").strip())


def _printer(value: str, data: Path | None = None) -> str:
    from studio.devices import find
    row = find(data, value or "")
    return row["id"] if row else ""


def _roll(data: Path) -> str:
    return read_installed(data)


def _asset(data: Path, asset_id: str) -> Path | None:
    if not asset_id or not asset_id.isalnum():
        return None
    folder = data / "assets"
    if not folder.is_dir():
        return None
    for path in folder.glob(asset_id + ".*"):
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            return path
    return None


def _png(img: Image.Image) -> str:
    raw = io.BytesIO()
    img.convert("L").save(raw, format="PNG")
    return raw.getvalue().hex() and __import__("base64").b64encode(raw.getvalue()).decode()


def _render(data: Path, doc: dict, values: dict | None = None):
    img, report = render_document(doc, values or {}, FONTS, lambda asset_id: _asset(data, asset_id), data / "user-fonts")
    report.update(readiness(doc, report.get("errors") or [], report, _roll(data)))
    return img, report


def _log(data: Path, client_id: str, tool: str, ok: bool, detail: str) -> None:
    with connect(data) as conn:
        conn.execute(
            "INSERT INTO mcp_ops (id, at, client_id, tool, ok, detail) VALUES (?, ?, ?, ?, ?, ?)",
            (uuid.uuid4().hex, now(), client_id[:40], tool[:40], 1 if ok else 0, detail[:180]),
        )
        conn.execute("DELETE FROM mcp_ops WHERE id NOT IN (SELECT id FROM mcp_ops ORDER BY at DESC LIMIT 2000)")
        conn.commit()


def _idem_get(conn, key: str, tool: str, request_hash: str):
    if not key:
        return None
    row = conn.execute("SELECT request_hash, payload FROM mcp_idem WHERE key=?", (key,)).fetchone()
    if not row:
        return None
    if row["request_hash"] != request_hash:
        return {"conflict": True}
    return json.loads(row["payload"])


def _idem_put(conn, key: str, tool: str, request_hash: str, payload: dict) -> None:
    if not key:
        return
    conn.execute(
        "INSERT OR IGNORE INTO mcp_idem (key, tool, request_hash, payload, created_at) VALUES (?, ?, ?, ?, ?)",
        (key[:80], tool, request_hash, json.dumps(payload, ensure_ascii=False), now()),
    )
    conn.commit()


def _request_hash(tool: str, args: dict) -> str:
    packed = json.dumps({"tool": tool, "args": args}, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(packed.encode()).hexdigest()


def _public_base() -> str:
    return os.environ.get("PRINT_PUBLIC_BASE", "http://127.0.0.1:8088").rstrip("/")


def _catalog() -> list[dict]:
    raw = os.environ.get("PRINT_MCP_CATALOG", "").strip()
    if not raw:
        return []
    path = Path(raw)
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return []
    items = [item for item in payload if isinstance(item, dict) and item.get("id")]
    if os.environ.get("PRINT_MCP_ALLOW_REAL") == "1":
        return items
    return [item for item in items if item.get("synthetic") is True]


def _draft_row(conn, draft_id: str):
    return conn.execute("SELECT * FROM mcp_drafts WHERE id=?", (draft_id,)).fetchone()


def _save_draft(conn, draft_id: str, revision: int, doc: dict) -> None:
    conn.execute(
        "INSERT INTO mcp_drafts (id, revision, document, updated_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET revision=excluded.revision, document=excluded.document, updated_at=excluded.updated_at",
        (draft_id, revision, json.dumps(doc, ensure_ascii=False), now()),
    )
    conn.commit()


def _text_object(text: str, size: float, bold: bool, x: float, y: float, w: float, h: float) -> dict:
    built = text_object({"text": text, "size_pt": size, "bold": bold}, x, y, w, h)
    if isinstance(built, str):
        raise ValueError(built)
    return built


def _place(doc: dict, kind: str, value: str, corner: str, w: float, h: float) -> dict:
    margin = 2.0
    if corner == "top_right":
        x, y = doc["width_mm"] - w - margin, margin
    elif corner == "bottom_left":
        x, y = margin, doc["height_mm"] - h - margin
    elif corner == "bottom_right":
        x, y = doc["width_mm"] - w - margin, doc["height_mm"] - h - margin
    else:
        x, y = margin, margin
    obj = {
        "id": new_id(), "type": kind, "value": value, "x_mm": round(x, 3), "y_mm": round(y, 3),
        "w_mm": w, "h_mm": h, "symbology": "qr" if kind == "qr" else "code128",
    }
    return obj


def _apply_ops(doc: dict, ops: list, data: Path) -> str | None:
    for op in ops:
        if not isinstance(op, dict):
            return "Операция макета должна быть объектом."
        name = str(op.get("op") or "")
        allowed = OP_FIELDS.get(name)
        if allowed is None:
            return "Неизвестная операция макета: " + (name or "без имени") + "."
        problem = unsupported(op, allowed)
        if problem:
            return problem + " Операция: " + name + "."
        if name == "add_text":
            try:
                x = float(op["x_mm"]) if "x_mm" in op else 2.0
                y = float(op["y_mm"]) if "y_mm" in op else 2.0
                w = float(op["w_mm"]) if "w_mm" in op else max(10.0, doc["width_mm"] - 4)
                h = float(op["h_mm"]) if "h_mm" in op else 8.0
            except (TypeError, ValueError):
                return "Координаты add_text должны быть числами."
            built = text_object(op, x, y, w, h)
            if isinstance(built, str):
                return built
            doc["objects"].append(built)
        elif name in {"add_qr", "add_barcode"}:
            kind = "qr" if name == "add_qr" else "barcode"
            placed = _place(
                doc, kind, str(op.get("value") or "")[:800], str(op.get("corner") or ""),
                float(op.get("w_mm") or (18 if kind == "qr" else 40)),
                float(op.get("h_mm") or (18 if kind == "qr" else 12)),
            )
            if "x_mm" in op:
                placed["x_mm"] = round(float(op["x_mm"]), 3)
            if "y_mm" in op:
                placed["y_mm"] = round(float(op["y_mm"]), 3)
            if name == "add_barcode":
                placed["symbology"] = str(op.get("symbology") or "code128")
            if name == "add_qr" and op.get("ecc") in {"L", "M", "Q", "H"}:
                placed["ecc"] = op["ecc"]
            doc["objects"].append(placed)
        elif name == "add_logo":
            query = str(op.get("name") or "").casefold().strip()
            if not query:
                return "Укажите точное имя изображения из библиотеки."
            with connect(data) as conn:
                rows = [dict(row) for row in conn.execute("SELECT id, name FROM assets")]
            hits = [row for row in rows if query in str(row["name"]).casefold()]
            if len(hits) != 1:
                return "В библиотеке нет одного логотипа с таким именем. Укажите точное имя из библиотеки изображений."
            w = float(op.get("w_mm") or 18)
            h = float(op.get("h_mm") or 10)
            corner = str(op.get("corner") or "top_left")
            placed = _place(doc, "text", "", corner, w, h)
            if "x_mm" in op:
                placed["x_mm"] = round(float(op["x_mm"]), 3)
            if "y_mm" in op:
                placed["y_mm"] = round(float(op["y_mm"]), 3)
            doc["objects"].append({
                "id": new_id(), "type": "image", "asset_id": hits[0]["id"],
                "x_mm": placed["x_mm"], "y_mm": placed["y_mm"], "w_mm": w, "h_mm": h, "fit": "contain",
            })
        elif name == "move":
            if "x_mm" in op and "dx_mm" in op:
                return "Для оси X укажите либо x_mm, либо dx_mm."
            if "y_mm" in op and "dy_mm" in op:
                return "Для оси Y укажите либо y_mm, либо dy_mm."
            target = _find_object(doc, str(op.get("object_id") or ""), str(op.get("type") or ""))
            if isinstance(target, str):
                return target
            problem = move_object(doc, target, op)
            if problem:
                return problem
        elif name == "style":
            target = _find_object(doc, str(op.get("object_id") or ""), str(op.get("type") or "text"))
            if isinstance(target, str):
                return target
            problem = apply_style(target, op)
            if problem:
                return problem
        elif name == "center":
            chosen = _targets(doc, op)
            if isinstance(chosen, str):
                return chosen
            problem = center_objects(doc, chosen, str(op.get("axis") or "both"))
            if problem:
                return problem
        elif name == "align":
            chosen = _targets(doc, op)
            if isinstance(chosen, str):
                return chosen
            problem = align_objects(doc, chosen, str(op.get("edge") or ""))
            if problem:
                return problem
        elif name == "distribute":
            chosen = _targets(doc, op)
            if isinstance(chosen, str):
                return chosen
            gap = float(op["gap_mm"]) if "gap_mm" in op else None
            problem = distribute_objects(doc, chosen, str(op.get("axis") or "v"), gap)
            if problem:
                return problem
        elif name == "autofit":
            chosen = _targets(doc, op)
            if isinstance(chosen, str):
                return chosen
            margin = 4.0
            for target in chosen:
                if target.get("type") != "text":
                    return "autofit применяется к тексту."
                target["autofit"] = True
                target["align"] = target.get("align") or "center"
                target["valign"] = target.get("valign") or "middle"
                if op.get("fill"):
                    target["x_mm"] = margin
                    target["y_mm"] = margin
                    target["w_mm"] = round(doc["width_mm"] - margin * 2, 3)
                    target["h_mm"] = round(doc["height_mm"] - margin * 2, 3)
        elif name == "resize":
            target = _find_object(doc, str(op.get("object_id") or ""), str(op.get("type") or ""))
            if isinstance(target, str):
                return target
            for key in ("x_mm", "y_mm", "w_mm", "h_mm"):
                if key in op:
                    target[key] = round(float(op[key]), 3)
            problem = None
            if target["w_mm"] <= 0 or target["h_mm"] <= 0:
                problem = "Ширина и высота должны быть больше нуля."
            else:
                problem = None
            from studio.layout_ops import _inside
            problem = problem or _inside(doc, target)
            if problem:
                return problem
        elif name == "duplicate":
            target = _find_object(doc, str(op.get("object_id") or ""), str(op.get("type") or ""))
            if isinstance(target, str):
                return target
            copies = int(op.get("copies") or 1)
            if copies < 1 or copies > 5:
                return "duplicate делает от 1 до 5 копий."
            dx = float(op.get("dx_mm") or (float(target["w_mm"]) + 2))
            dy = float(op.get("dy_mm") or 0)
            for step in range(1, copies + 1):
                clone = dict(target)
                clone["id"] = new_id()
                clone["x_mm"] = round(float(target["x_mm"]) + dx * step, 3)
                clone["y_mm"] = round(float(target["y_mm"]) + dy * step, 3)
                from studio.layout_ops import _inside
                problem = _inside(doc, clone)
                if problem:
                    return problem
                doc["objects"].append(clone)
    return None


def _find_object(doc: dict, object_id: str, kind: str):
    objects = doc.get("objects") or []
    if object_id:
        for obj in objects:
            if obj.get("id") == object_id:
                return obj
        return "Объект не найден."
    pool = [obj for obj in objects if not kind or obj.get("type") == kind]
    if len(pool) != 1:
        return "Нужен object_id: объектов такого типа " + str(len(pool)) + "."
    return pool[0]


def _preview_payload(img: Image.Image, report: dict, doc: dict) -> dict:
    encoded = _png(img)
    fmt = get_format(doc["media_id"]) or {}
    return {
        "png_base64": encoded,
        "mime": "image/png",
        "width_px": img.width,
        "height_px": img.height,
        "width_mm": doc["width_mm"],
        "height_mm": doc["height_mm"],
        "media_id": doc["media_id"],
        "media_title": fmt.get("short_ru") or doc["media_id"],
        "warnings": report.get("warnings") or [],
        "errors": report.get("errors") or [],
        "layout_ok": report.get("layout_ok"),
        "roll_match": report.get("roll_match"),
        "print_block": report.get("print_block"),
        "edit_allowed": True,
        "empty": layout_empty(doc),
    }


def _spool(data: Path, img: Image.Image, doc: dict, copies: int, template_id: str) -> dict:
    if doc["media_id"] != _roll(data):
        fmt = get_format(doc["media_id"]) or {}
        roll_fmt = get_format(_roll(data)) or {}
        return _fail(
            "Печать заблокирована: записанный рулон и макет разного размера.",
            print_block="roll",
            roll=_roll(data),
            roll_title=roll_fmt.get("short_ru") or _roll(data),
            media_id=doc["media_id"],
            media_title=fmt.get("short_ru") or doc["media_id"],
            edit_allowed=True,
            remedy="Откройте макет под установленный рулон или запишите другой рулон. Размер макета сам рулон не меняет.",
            status="DRAFT",
        )
    if layout_empty(doc):
        return _fail("Макет пустой. На принтер он не отправляется.", print_block="empty", edit_allowed=True, status="DRAFT")
    profile = profile_for(doc["media_id"])
    build_label_job, bitmap_to_image = load_builders()
    spool = data / "spool"
    spool.mkdir(parents=True, exist_ok=True)
    status = "PREPARED" if physical_enabled() else "accepted_file"
    jobs = []
    digest = ""
    count = max(1, min(50, int(copies)))
    for _ in range(count):
        blob = build_label_job(
            img, doc["width_mm"], doc["height_mm"], 1,
            gap_mm=profile["gap_mm"], density=profile["density"], direction=profile["direction"],
            speed_ips=profile["speed_ips"], shift_x_dots=profile["shift_x_dots"], shift_y_dots=profile["shift_y_dots"],
            omit_gap=bool(profile.get("keep_calibrated_gap")),
            home_before_print=bool(profile.get("keep_calibrated_gap")),
        )
        back = bitmap_to_image(blob, img.width, img.height)
        if back.tobytes() != img.tobytes():
            return _fail("Растр не совпал с BITMAP. Файл не записан.", status="FAILED")
        digest = hashlib.sha256(blob).hexdigest()
        with connect(data) as conn:
            job_id = add_job(conn, "office", doc, 1, status, "", template_id)
        (spool / f"{job_id}.tspl").write_bytes(blob)
        img.save(spool / f"{job_id}.png")
        jobs.append({"id": job_id, "status": status, "raster_hash": digest})
    return {"ok": True, "jobs": jobs, "raster_hash": digest, "copies": count}


def printers_list(data: Path | None = None) -> dict:
    from studio.devices import catalog
    return _ok(printers=catalog(data))


def printer_status_tool(data: Path, printer: str) -> dict:
    from studio.devices import find
    row = find(data, printer or "tsc-te200")
    if not row:
        return _fail("Неизвестный принтер. Добавьте его в printers.json или выберите принтер из списка.")
    device = row["id"]
    if row["compatibility"] != "sample":
        return _ok(
            printer=device,
            device_status="UNKNOWN",
            compatibility="operator-configured",
            queue=row["queue"],
            paper_out_confirmed=False,
            message="Профиль задан оператором. Готовность устройства и выход бумаги этим ответом не подтверждаются.",
        )
    live = printer_status(_roll(data))
    if device == "canon-mp495":
        canon = live.get("canon") or {"color": "DEGRADED", "message": "Canon MP495: цветная печать неисправна."}
        return _ok(printer=device, status="DEGRADED" if canon.get("color") == "DEGRADED" else "UNKNOWN", **canon)
    label = live.get("label") or ""
    state = "UNKNOWN"
    if not physical_enabled():
        state = "UNKNOWN"
    elif live.get("connected"):
        state = "READY"
    elif "не виден" in label.lower() or live.get("usb") is False:
        state = "OFFLINE"
    return _ok(printer=device, device_status=state, label=label, message=live.get("message"), connected=bool(live.get("connected")), paper_out_confirmed=False)


def capabilities(printer: str, data: Path | None = None) -> dict:
    from studio.devices import find
    row = find(data, printer or "tsc-te200")
    if not row:
        return _fail("Неизвестный принтер.")
    device = row["id"]
    if row["compatibility"] != "sample":
        return _ok(
            printer=device,
            kind=row["kind"],
            queue=row["queue"],
            compatibility="operator-configured",
            note="Профиль не подтверждён на этом стенде. Предпросмотр возможен. Калибровка образца на него не копируется, и файл для устройства не создаётся.",
        )
    if device == "canon-mp495":
        return _ok(printer=device, pages=["A4"], color="DEGRADED", duplex=False, note="Настройки очереди не меняются. Цветная печать неисправна.")
    if device != "tsc-te200":
        return _fail("Неизвестный принтер.")
    items = []
    for media_id in ("THERMO-ECO-100x50", "THERMO-ECO-75x120"):
        profile = profile_for(media_id)
        fmt = get_format(media_id)
        items.append({
            "media_id": media_id,
            "title": fmt["short_ru"],
            "dots": fmt["canvas_dots"],
            "speed": profile["speed_ips"],
            "density": profile["density"],
            "shift": [profile["shift_x_dots"], profile["shift_y_dots"]],
            "keep_calibrated_gap": bool(profile.get("keep_calibrated_gap")),
        })
    return _ok(printer=device, formats=items, commands="Только серверные профили. Произвольный TSPL недоступен.")


def media_status(data: Path) -> dict:
    media_id = _roll(data)
    fmt = get_format(media_id) or {}
    return _ok(
        installed_media_id=media_id,
        title=fmt.get("short_ru") or media_id,
        gap_measured=False,
        sensor_measured=False,
        source="recorded-roll",
    )


def media_set(data: Path, args: dict) -> dict:
    """Record the roll the owner says is loaded. Does not print or calibrate."""
    printer = str(args.get("printer") or "").strip().lower()
    if printer != "tsc-te200":
        return _fail("Смена записанного рулона доступна только для tsc-te200.")
    if not str(args.get("idempotency_key") or "").strip():
        return _fail("Нужен idempotency_key.")
    media_id = _media(str(args.get("media") or ""))
    if not media_id:
        return _fail("Неизвестный формат. Допустимы 100x50 и 75x120.")
    try:
        saved = record_installed(data, media_id, ACTOR.get() or "mcp", "media.set")
    except RollBusy as exc:
        return _fail(str(exc), sent_to_printer=False)
    except RollWriteError as exc:
        return _fail(str(exc), sent_to_printer=False)
    current = get_format(saved["installed_media_id"]) or {}
    previous = get_format(saved["previous_media_id"]) or {}
    return _ok(
        printer="tsc-te200",
        previous_media_id=saved["previous_media_id"],
        previous_title=previous.get("short_ru") or saved["previous_media_id"],
        installed_media_id=saved["installed_media_id"],
        title=current.get("short_ru") or saved["installed_media_id"],
        changed=saved["changed"],
        voided_permissions=saved["voided_permissions"],
        gap_measured=False,
        sensor_measured=False,
        source="owner-message",
        sent_to_printer=False,
        note="Записанное состояние изменено по сообщению владельца. Датчик зазор не измерял. Команда на принтер не уходила.",
    )


def consumables(data: Path) -> dict:
    return _ok(
        te200="Датчик расходников TE200 этим сервисом не читается. Рулон берётся из записанного состояния.",
        canon="Цвет Canon DEGRADED. Уровни картриджей этим сервисом не читаются. Прочистка недоступна.",
        installed_media_id=_roll(data),
    )


def templates(data: Path, shelf: str) -> dict:
    _boot(data)
    with connect(data) as conn:
        rows = list_templates(conn)
    selected = rows
    if shelf == "archive":
        selected = [row for row in rows if row.get("archive")]
    elif shelf != "all":
        selected = [row for row in rows if not row.get("archive")]
    brief = [{"id": row["id"], "name": row["name"], "media_id": row["media_id"], "revision": row["revision"], "empty": row.get("empty"), "archive": row.get("archive")} for row in selected]
    return _ok(templates=brief[:100], count=len(brief))


def template_get(data: Path, template_id: str) -> dict:
    _boot(data)
    with connect(data) as conn:
        row = get_template(conn, template_id)
    if not row:
        return _fail("Шаблон не найден.")
    return _ok(template=row)


def template_preview(data: Path, template_id: str) -> dict:
    got = template_get(data, template_id)
    if not got.get("ok"):
        return got
    doc = got["template"]["document"]
    img, report = _render(data, doc, {})
    body = _ok(template_id=template_id, revision=got["template"]["revision"], **_preview_payload(img, report, doc))
    return body


def template_write(data: Path, args: dict, template_id: str | None) -> dict:
    _boot(data)
    doc, errors = validate_document(args.get("document") or {})
    if doc is None:
        return _fail("Макет шаблона не принят.", errors=errors)
    with connect(data) as conn:
        try:
            saved = save_template(conn, doc, "office", template_id, args.get("revision"))
        except KeyError:
            return _fail("Шаблон не найден.")
        except RuntimeError:
            return _fail("Версия шаблона устарела. Прочитайте шаблон ещё раз.")
    return _ok(template=saved)


def _store_draft(data: Path, doc: dict) -> dict:
    clean, errors = validate_document(doc)
    if clean is None:
        return _fail("Макет не собран.", errors=errors, code="layout_rejected")
    draft_id = uuid.uuid4().hex
    with connect(data) as conn:
        _save_draft(conn, draft_id, 1, clean)
    return _ok(draft_id=draft_id, revision=1, document=clean, status="DRAFT")


def label_create(data: Path, args: dict) -> dict:
    media_id = _media(str(args.get("media") or ""))
    if not media_id:
        return _fail("Нужен размер 100×50 или 75×120.", code="unsupported_parameter")
    if args.get("lines") and args.get("layout"):
        return _fail("Передайте либо lines, либо layout. Сервер не смешивает два описания.", code="unsupported_parameter")
    doc = blank_document(media_id, str(args.get("name") or "Новая этикетка")[:120])
    doc["category"] = "общее"
    if args.get("layout"):
        problem = layout_spec(doc, args["layout"])
        if problem:
            return _fail(problem, code="unsupported_parameter")
    else:
        problem = stack_lines(doc, list(args.get("lines") or [])[:12], 2.0)
        if problem:
            return _fail(problem, code="unsupported_parameter")
    return _store_draft(data, doc)


def label_layout(data: Path, args: dict) -> dict:
    """Create a draft from intent. Geometry is computed on the server."""
    media_id = _media(str(args.get("media") or ""))
    if not media_id:
        return _fail("Нужен размер 100×50 или 75×120.", code="unsupported_parameter")
    spec = args.get("layout") if isinstance(args.get("layout"), dict) else {
        "placement": args.get("placement") or "center",
        "margin_mm": args.get("margin_mm", 4),
        "gap_mm": args.get("gap_mm", 2),
        "lines": args.get("lines"),
    }
    doc = blank_document(media_id, str(args.get("name") or "Новая этикетка")[:120])
    doc["category"] = "общее"
    problem = layout_spec(doc, spec)
    if problem:
        return _fail(problem, code="unsupported_parameter")
    saved = _store_draft(data, doc)
    if not saved.get("ok"):
        return saved
    saved["geometry"] = "server"
    saved["placement"] = "center"
    saved["note"] = "Координаты и размеры блоков посчитал сервер. Текст внутри блоков выровнен по центру, размер шрифта подбирается в блок."
    return saved


def label_update(data: Path, args: dict) -> dict:
    draft_id = str(args.get("draft_id") or "")
    with connect(data) as conn:
        row = _draft_row(conn, draft_id)
        if not row:
            return _fail("Черновик не найден.")
        if int(args.get("revision") or 0) != int(row["revision"]):
            return _fail("Версия черновика устарела.", revision=int(row["revision"]), status="DRAFT")
        doc = json.loads(row["document"])
        problem = _apply_ops(doc, list(args.get("operations") or [])[:20], data)
        if problem:
            return _fail(problem, code="unsupported_parameter")
        if args.get("reject_overlap"):
            hits = overlaps(doc)
            if hits:
                return _fail("Объекты пересекаются.", code="overlap", overlaps=hits, status="DRAFT")
        clean, errors = validate_document(doc)
        if clean is None or errors:
            return _fail("Макет после правки не принят.", errors=errors, status="DRAFT")
        revision = int(row["revision"]) + 1
        void_draft_tokens(conn, draft_id)
        _save_draft(conn, draft_id, revision, clean)
    return _ok(draft_id=draft_id, revision=revision, document=clean, status="DRAFT", note="Прежние разрешения на печать этого черновика аннулированы.")


def label_preview(data: Path, args: dict) -> dict:
    doc, error = _document_from_args(data, args)
    if error:
        return error
    img, report = _render(data, doc, args.get("data") if isinstance(args.get("data"), dict) else {})
    return _ok(draft_id=args.get("draft_id"), revision=args.get("revision"), status="PREVIEW_READY", **_preview_payload(img, report, doc))


def label_validate(data: Path, args: dict) -> dict:
    preview = label_preview(data, args)
    if not preview.get("ok"):
        return preview
    return _ok(
        draft_id=args.get("draft_id"),
        revision=preview.get("revision") or args.get("revision"),
        layout_ok=preview.get("layout_ok"),
        roll_match=preview.get("roll_match"),
        print_block=preview.get("print_block"),
        empty=preview.get("empty"),
        errors=preview.get("errors"),
        warnings=preview.get("warnings"),
        edit_allowed=True,
        status="PREVIEW_READY" if preview.get("layout_ok") else "DRAFT",
    )


def _document_from_args(data: Path, args: dict):
    if args.get("draft_id"):
        with connect(data) as conn:
            row = _draft_row(conn, str(args["draft_id"]))
        if not row:
            return None, _fail("Черновик не найден.")
        if args.get("revision") is not None and int(args["revision"]) != int(row["revision"]):
            return None, _fail("Версия черновика устарела.", revision=int(row["revision"]))
        return json.loads(row["document"]), None
    if isinstance(args.get("document"), dict):
        doc, errors = validate_document(args["document"])
        if doc is None:
            return None, _fail("Макет не принят.", errors=errors)
        return doc, None
    return None, _fail("Нужен draft_id или документ.")


def label_batch(data: Path, args: dict) -> dict:
    doc, error = _document_from_args(data, args)
    if error:
        return error
    rows = args.get("rows") if isinstance(args.get("rows"), list) else []
    if not rows:
        return _fail("Нет строк партии.")
    if len(rows) > 50:
        return _fail("В одной партии не больше 50 строк.")
    made = []
    for index, row in enumerate(rows, start=1):
        values = row.get("data") if isinstance(row, dict) else {}
        copies = int(row.get("copies") or 1) if isinstance(row, dict) else 1
        img, report = _render(data, doc, values if isinstance(values, dict) else {})
        if report.get("errors") or layout_empty(doc):
            return _fail("Строка " + str(index) + " не готовится.", errors=report.get("errors"), status="FAILED")
        spooled = _spool(data, img, doc, copies, str(args.get("template_id") or ""))
        if not spooled.get("ok"):
            return spooled
        made.extend(spooled["jobs"])
    return _ok(jobs=made, count=len(made), status="PREPARED" if physical_enabled() else "accepted_file", physical=False, note="Партия записана. На принтер ничего не ушло.")


def _catalog_hit(item: dict) -> dict:
    hit = {key: item.get(key) for key in ("id", "title", "kind", "number", "date", "counterparty", "pages", "synthetic")}
    if item.get("source"):
        hit["source"] = item.get("source")
    return hit


def document_search(args: dict) -> dict:
    items = _catalog()
    query = str(args.get("query") or "").casefold()
    kind = str(args.get("kind") or "").casefold()
    number = str(args.get("number") or "").casefold()
    date = str(args.get("date") or "")
    party = str(args.get("counterparty") or "").casefold()
    hits = []
    for item in items:
        blob = " ".join(str(item.get(key) or "") for key in ("title", "kind", "number", "date", "counterparty", "text")).casefold()
        if query and query not in blob:
            continue
        if kind and kind not in str(item.get("kind") or "").casefold():
            continue
        if number and number not in str(item.get("number") or "").casefold():
            continue
        if date and date not in str(item.get("date") or ""):
            continue
        if party and party not in str(item.get("counterparty") or "").casefold():
            continue
        hits.append(_catalog_hit(item))
    from studio.enhance import list_imports
    for item in list_imports(data_dir(), ACTOR.get()):
        blob = " ".join(str(item.get(key) or "") for key in ("title", "kind", "date")).casefold()
        if query and query not in blob:
            continue
        if kind and kind not in str(item.get("kind") or "").casefold():
            continue
        if date and date not in str(item.get("date") or ""):
            continue
        hits.append(_catalog_hit(item))
    if not items and not hits:
        return _ok(documents=[], count=0, note="Каталог разрешённых документов пуст. Весь архив к модели не подключён.")
    choose = len(hits) > 1
    return _ok(documents=hits[:20], count=len(hits), choose=choose, note="Найдено несколько документов. Выберите id." if choose else "")


def _doc(document_id: str) -> dict | None:
    for item in _catalog():
        if item.get("id") == document_id:
            return item
    from studio.enhance import import_record
    return import_record(data_dir(), document_id)


def document_get(document_id: str) -> dict:
    item = _doc(document_id)
    if not item:
        return _fail("Документ не найден в разрешённом каталоге.")
    meta = _catalog_hit(item)
    if item.get("sha256"):
        meta["sha256"] = item.get("sha256")
    if item.get("print_sha256"):
        meta["print_sha256"] = item.get("print_sha256")
        meta["normalized"] = bool(item.get("normalized"))
    return _ok(document=meta)


def _page_name(item: dict, page: int) -> str:
    previews = item.get("previews")
    if isinstance(previews, list) and 1 <= page <= len(previews):
        return str(previews[page - 1])
    return str(item.get("preview") or "")


def document_preview(document_id: str, page: int) -> dict:
    item = _doc(document_id)
    if not item:
        return _fail("Документ не найден в разрешённом каталоге.")
    pages = int(item.get("pages") or 1)
    if page < 1 or page > pages:
        return _fail("Такой страницы нет.", pages=pages)
    if item.get("import_root"):
        root = Path(str(item["import_root"])).resolve()
        name = f"{item['id']}-p{int(page)}.png"
        path = root / name
        try:
            resolved = path.resolve()
        except OSError:
            return _fail("Изображение страницы не открылось.")
        if resolved.parent != root:
            return _fail("Изображение вне каталога запрещено.")
    else:
        preview = _page_name(item, page)
        if not preview:
            return _fail("Для этого документа сервер не хранит изображение страницы.")
        catalog = os.environ.get("PRINT_MCP_CATALOG", "").strip()
        if not catalog:
            return _fail("Каталог документов не настроен.")
        path = Path(catalog).parent / str(preview)
        catalog_root = Path(catalog).parent.resolve()
        try:
            resolved = path.resolve()
        except OSError:
            return _fail("Изображение страницы не открылось.")
        if catalog_root not in resolved.parents and resolved != catalog_root:
            return _fail("Изображение вне каталога запрещено.")
    if not resolved.is_file():
        return _fail("Изображение страницы не найдено.")
    raw = resolved.read_bytes()
    if not raw.startswith(b"\x89PNG"):
        return _fail("Предпросмотр должен быть PNG, подготовленным сервером.")
    import base64
    return _ok(
        document_id=document_id,
        page=page,
        pages=pages,
        mime="image/png",
        representation="png-of-pdf-page",
        pdf_stored=bool(item.get("pdf")),
        png_base64=base64.b64encode(raw).decode(),
        synthetic=bool(item.get("synthetic")),
        **({"source": item.get("source")} if item.get("source") else {}),
    )


def _expires() -> str:
    from studio.printflow import plus_minutes, review_minutes
    return plus_minutes(now(), review_minutes())


def document_prepare(data: Path, args: dict) -> dict:
    item = _doc(str(args.get("document_id") or ""))
    if not item:
        return _fail("Документ не найден в разрешённом каталоге.")
    printer = _printer(str(args.get("printer") or "canon-mp495"), data)
    from studio.devices import find
    chosen = find(data, printer)
    if not chosen or chosen.get("kind") != "document":
        return _fail("Документ готовится на принтере документов из каталога.")
    pages = args.get("pages") or [1]
    if not isinstance(pages, list) or not pages or any(not isinstance(page, int) for page in pages):
        return _fail("Нужен список номеров страниц.")
    if any(page < 1 or page > int(item.get("pages") or 1) for page in pages):
        return _fail("Страница вне документа.")
    copies = max(1, min(20, int(args.get("copies") or 1)))
    sheets = []
    for page in pages:
        preview = document_preview(item["id"], int(page))
        if not preview.get("ok"):
            return preview
        import base64
        sheets.append(Image.open(io.BytesIO(base64.b64decode(preview["png_base64"]))).convert("L"))
    if len(sheets) == 1:
        image = sheets[0]
    else:
        width = max(sheet.width for sheet in sheets)
        height = sum(sheet.height for sheet in sheets)
        image = Image.new("L", (width, height), "white")
        top = 0
        for sheet in sheets:
            image.paste(sheet, (0, top))
            top += sheet.height
    raw_io = io.BytesIO()
    image.save(raw_io, format="PNG")
    raw = raw_io.getvalue()
    warnings = []
    if args.get("color"):
        if printer == "canon-mp495":
            warnings.append("Цветная печать Canon неисправна. Задание можно подготовить, но цвет на листе не гарантируется.")
        else:
            warnings.append("Цвет для этого принтера не подтверждён и не включается.")
    if chosen.get("compatibility") != "sample":
        warnings.append("Профиль задан оператором. Физическая передача в его очередь не подтверждена.")
        return _ok(
            status="PREVIEW_ONLY",
            printer=printer,
            compatibility="operator-configured",
            sent=False,
            paper_out_confirmed=False,
            png_base64=__import__("base64").b64encode(raw).decode(),
            warnings=warnings,
            note="Профиль не копирует образец. Разрешение на печать не создаётся, пока транспорт этого устройства не проверен отдельно.",
        )
    digest = hashlib.sha256(raw).hexdigest()
    job_id = uuid.uuid4().hex
    spool = data / "spool"
    spool.mkdir(parents=True, exist_ok=True)
    (spool / f"{job_id}.png").write_bytes(raw)
    code = secrets.token_hex(4)
    with connect(data) as conn:
        conn.execute(
            """INSERT INTO mcp_docjobs
               (id, document_id, pages, copies, printer, payload_hash, status, created_at, expires_at, error, confirm_code, client_id)
               VALUES (?, ?, ?, ?, ?, ?, 'AWAITING_CONFIRMATION', ?, ?, '', ?, ?)""",
            (job_id, item["id"], json.dumps(pages), copies, printer, digest, now(), _expires(), code, ACTOR.get()[:40]),
        )
        conn.commit()
    return _ok(
        job_id=job_id,
        status="AWAITING_CONFIRMATION",
        document_id=item["id"],
        pages=pages,
        copies=copies,
        printer=printer,
        payload_hash=digest,
        mime="image/png",
        png_base64=__import__("base64").b64encode(raw).decode(),
        width_mm=int(item.get("width_mm") or 210),
        height_mm=int(item.get("height_mm") or 297),
        warnings=warnings,
        confirm_url=f"{_public_base()}/print/confirm/{job_id}",
        note="Это изображение подготовленной страницы. Аргумент инструмента печать не начинает.",
    )


def print_prepare(data: Path, args: dict) -> dict:
    doc, error = _document_from_args(data, args)
    if error:
        return error
    printer = _printer(str(args.get("printer") or "tsc-te200"), data)
    from studio.devices import find
    chosen = find(data, printer)
    if not chosen or chosen.get("kind") != "label":
        return _fail("Этикетка готовится на принтере этикеток из каталога.")
    if chosen.get("compatibility") != "sample":
        img, report = _render(data, doc, args.get("data") if isinstance(args.get("data"), dict) else {})
        if report.get("errors"):
            return _fail("Макет не готов.", errors=report.get("errors"), status="DRAFT")
        return _ok(
            status="PREVIEW_ONLY",
            printer=printer,
            compatibility="operator-configured",
            sent=False,
            paper_out_confirmed=False,
            png_base64=_png(img),
            note="Профиль не копирует калибровку образца. Файл для принтера не создаётся, пока транспорт этого устройства не проверен отдельно.",
        )
    if printer != "tsc-te200":
        return _fail("Этикетка образца готовится только на tsc-te200.")
    copies = max(1, min(50, int(args.get("copies") or 1)))
    img, report = _render(data, doc, args.get("data") if isinstance(args.get("data"), dict) else {})
    if report.get("errors"):
        return _fail("Макет не готов.", errors=report.get("errors"), status="DRAFT")
    spooled = _spool(data, img, doc, copies, str(args.get("template_id") or ""))
    if not spooled.get("ok"):
        return spooled
    draft_id = str(args.get("draft_id") or "")
    revision = int(args.get("revision") or 0)
    with connect(data) as conn:
        if draft_id:
            void_draft_tokens(conn, draft_id)
        token = issue_token(
            conn, [job["id"] for job in spooled["jobs"]], spooled["raster_hash"],
            channel="mcp", draft_id=draft_id, revision=revision, copies=copies, printer=printer,
            client_id=ACTOR.get(), require_physical=False,
        )
        for job in spooled["jobs"]:
            conn.execute("UPDATE jobs SET status=? WHERE id=?", ("AWAITING_CONFIRMATION", job["id"]))
        conn.commit()
    if not token:
        return _fail("Разрешение на печать не создано.", status="DRAFT", sent=False)
    encoded = _png(img)
    return _ok(
        draft_id=draft_id,
        revision=revision,
        jobs=[{"id": job["id"], "status": "AWAITING_CONFIRMATION"} for job in spooled["jobs"]],
        copies=copies,
        printer=printer,
        media_id=doc["media_id"],
        status="AWAITING_CONFIRMATION",
        payload_hash=spooled["raster_hash"],
        print_token=token,
        confirm_url=f"{_public_base()}/print/confirm/{token}",
        consent={
            "channels": ["elicitation", "fallback_page"],
            "text_reply_is_consent": False,
            "model_cannot_self_approve": True,
            "binds": {
                "draft_id": draft_id,
                "revision": revision,
                "payload_hash": spooled["raster_hash"],
                "printer": printer,
                "media_id": doc["media_id"],
                "copies": copies,
                "client_id": (ACTOR.get() or "")[:40],
            },
        },
        mime="image/png",
        png_base64=encoded,
        width_px=img.width,
        height_px=img.height,
        width_mm=doc["width_mm"],
        height_mm=doc["height_mm"],
        warnings=report.get("warnings") or [],
        paper_out_confirmed=False,
        note="Изображение собрано из подготовленного растра. На принтер ничего не ушло. Слова в чате сами по себе печать не разрешают: нужна карточка клиента или резервная страница.",
    )


def _client_owns(row) -> str | None:
    owner = (row["client_id"] or "") if "client_id" in row.keys() else ""
    actor = (ACTOR.get() or "")[:40]
    if owner and actor != owner:
        return "Подтверждение относится к другому клиенту. Это задание из этой сессии не исполняется."
    return None


def _execute_label(data: Path, token: str) -> dict:
    with connect(data) as conn:
        row = conn.execute("SELECT * FROM print_tokens WHERE token=?", (token,)).fetchone()
    if not row:
        return _fail("Подготовленное задание не найдено.", status="UNKNOWN", sent=False)
    if (row["channel"] or "web") != "mcp":
        return _fail("Этот токен не принадлежит MCP.", status="FAILED", sent=False)
    foreign = _client_owns(row)
    if foreign:
        return _fail(foreign, status="AWAITING_CONFIRMATION", sent=False)
    from studio.printflow import consent_block
    block = consent_block(row)
    if block == "used":
        return _fail("Это разрешение уже использовано. Повторная отправка заблокирована.", status="FAILED", sent=False)
    if block in {"review_expired", "execute_expired"}:
        return _fail("Срок разрешения истёк. Подготовьте задание ещё раз.", status="EXPIRED", sent=False)
    if not row["approved_at"]:
        return _fail(
            "Печать не подтверждена человеком. Карточка клиента или резервная страница должны записать согласие. Текст модели и флаг confirmed печать не разрешают.",
            status="AWAITING_CONFIRMATION",
            confirm_url=f"{_public_base()}/print/confirm/{token}",
            consent_channels=["elicitation", "fallback_page"],
            sent=False,
            print_token=token,
        )
    if not physical_enabled():
        job_ids = [item for item in str(row["job_ids"] or "").split(",") if item]
        with connect(data) as conn:
            current = conn.execute("SELECT used_at, approved_at, expires_at, execute_until FROM print_tokens WHERE token=?", (token,)).fetchone()
            if not current or consent_block(current) is not None or not current["approved_at"]:
                return _fail("Разрешение уже недействительно.", status="FAILED", sent=False)
            marked = conn.execute(
                "UPDATE print_tokens SET used_at=? WHERE token=? AND used_at IS NULL AND approved_at IS NOT NULL",
                (now(), token),
            )
            if marked.rowcount != 1:
                return _fail("Это разрешение уже использовано. Повторная отправка заблокирована.", status="FAILED", sent=False)
            for job_id in job_ids:
                path = data / "spool" / f"{job_id}.tspl"
                file_hash = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
                if file_hash != row["payload_hash"]:
                    conn.execute("UPDATE jobs SET status=?, error=? WHERE id=?", ("FAILED", "Растр изменился после разрешения.", job_id))
                    conn.commit()
                    return _fail("Макет изменился после разрешения. Повтор не отправляется.", status="FAILED", sent=False)
                conn.execute("UPDATE jobs SET status=?, error=? WHERE id=?", ("accepted_file", "", job_id))
            conn.commit()
        return _ok(
            status="accepted_file",
            sent=False,
            jobs=[{"id": job_id, "status": "accepted_file"} for job_id in job_ids],
            physical_confirmation=False,
            paper_out_confirmed=False,
            note="Файловый транспорт записал задание и не вызывал принтер.",
        )
    with connect(data) as conn:
        claimed = claim_token(conn, token, "ПЕЧАТАТЬ")
    if isinstance(claimed, str):
        return _fail(claimed, status="FAILED", sent=False)
    job_ids, digest = claimed
    sent = []
    for job_id in job_ids:
        path = data / "spool" / f"{job_id}.tspl"
        file_hash = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
        if file_hash != digest:
            with connect(data) as conn:
                conn.execute("UPDATE jobs SET status=?, error=? WHERE id=?", ("FAILED", "Растр изменился после разрешения.", job_id))
                conn.commit()
            return _fail("Макет изменился после разрешения. Повтор не отправляется.", status="FAILED", sent=sent)
        if os.environ.get("STUDIO_LP_IS_TEST") != "1" and not os.path.exists(os.environ.get("USB_NODE", "/dev/usb/lp2")):
            with connect(data) as conn:
                conn.execute("UPDATE jobs SET status=?, error=? WHERE id=?", ("FAILED", "USB недоступен.", job_id))
                conn.commit()
            return _fail("TSC TE200 не виден на USB. Задание не отправлено и не повторяется.", status="FAILED", sent=False)
        try:
            code, detail = submit_raw(path, job_id)
        except Exception as exc:
            code, detail = 1, str(exc)[:180]
        status = "SENT_TO_PRINTER" if code == 0 else "FAILED"
        with connect(data) as conn:
            conn.execute("UPDATE jobs SET status=?, error=? WHERE id=?", (status, "" if code == 0 else detail, job_id))
            conn.commit()
        sent.append({"id": job_id, "status": status})
        if code != 0:
            return _fail("Очередь не приняла задание. Автоматического повтора нет.", status="FAILED", detail=detail, sent=sent, physical_confirmation=False)
    return _ok(status="SENT_TO_PRINTER", sent=True, jobs=sent, physical_confirmation=False, paper_out_confirmed=False, note="Задание передано в очередь. Выход бумаги этим ответом не подтверждается.")


def _execute_doc(data: Path, job_id: str) -> dict:
    with connect(data) as conn:
        row = conn.execute("SELECT * FROM mcp_docjobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        return None
    foreign = _client_owns(row)
    if foreign:
        return _fail(foreign, status="AWAITING_CONFIRMATION", sent=False)
    from studio.printflow import consent_block
    block = consent_block(row)
    if block == "used":
        return _fail("Это разрешение уже использовано.", status="FAILED", sent=False)
    if block in {"review_expired", "execute_expired"}:
        return _fail("Срок разрешения истёк. Подготовьте задание ещё раз.", status="EXPIRED", sent=False)
    if not row["approved_at"]:
        return _fail(
            "Печать документа не подтверждена на внутренней странице.",
            status="AWAITING_CONFIRMATION",
            confirm_url=f"{_public_base()}/print/confirm/{job_id}",
            sent=False,
        )
    path = data / "spool" / f"{job_id}.png"
    file_hash = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
    if file_hash != row["payload_hash"]:
        return _fail("Страница изменилась после разрешения. Повтор не отправляется.", status="FAILED", sent=False)
    if row["printer"] != "canon-mp495":
        return _fail(
            "Транспорт этого принтера не подтверждён. На очередь ничего не отправлено.",
            status="FAILED",
            sent=False,
            error_code="TRANSPORT_UNVERIFIED",
        )
    # Commit the one-shot claim before transport. A crash leaves delivery
    # unknown, never a reusable permission. Cancellation competes for this row.
    physical = physical_enabled()
    with connect(data) as conn:
        stamp = now()
        claim = conn.execute(
            """UPDATE mcp_docjobs SET used_at=?, status=?
               WHERE id=? AND used_at IS NULL AND approved_at IS NOT NULL
               AND status='CONFIRMED' AND COALESCE(execute_until, expires_at)>=?
               AND payload_hash=? AND client_id=?""",
            (stamp, "DELIVERY_UNKNOWN" if physical else "accepted_file",
             job_id, stamp, file_hash, row["client_id"]),
        )
        conn.commit()
        if claim.rowcount != 1:
            return _fail("Разрешение уже недействительно.", status="FAILED", sent=False)
    if not physical:
        return _ok(status="accepted_file", sent=False, copies=row["copies"], physical_confirmation=False)
    program = os.environ.get("STUDIO_LP", "/usr/bin/lp")
    import subprocess
    try:
        proc = subprocess.run([program, "-d", "Canon-MP495", "-n", str(row["copies"]), "-t", job_id, str(path)], capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return _fail("Результат доставки неизвестен. Повтор заблокирован.", status="DELIVERY_UNKNOWN")
    if proc.returncode:
        return _fail("Очередь не подтвердила приём. Повтор заблокирован.", status="DELIVERY_UNKNOWN")
    with connect(data) as conn:
        conn.execute("UPDATE mcp_docjobs SET status='SENT_TO_PRINTER' WHERE id=? AND status='DELIVERY_UNKNOWN'", (job_id,))
        conn.commit()
    return _ok(status="SENT_TO_PRINTER", sent=True, physical_confirmation=False, paper_out_confirmed=False, copies=row["copies"])


def print_execute(data: Path, args: dict) -> dict:
    if args.get("confirmed") is True or any(key in args for key in ("phrase", "code", "confirm_code")):
        return _fail("Флаг и фраза из аргумента инструмента печать не разрешают.", status="AWAITING_CONFIRMATION", sent=False)
    token = str(args.get("print_token") or args.get("job_id") or "")
    from studio.enhance import execute_bound_batch
    bound = execute_bound_batch(data, token) if token else None
    if bound is not None:
        return bound
    doc_result = _execute_doc(data, token)
    if doc_result is not None:
        return doc_result
    if not token:
        return _fail("Нужен print_token подготовленного задания.", sent=False)
    return _execute_label(data, token)


def _actor_sees(conn, job_id: str) -> bool:
    """An MCP caller sees only their own job. The local studio process has no actor."""
    if not (ACTOR.get() or "").strip():
        return True
    from studio.enhance import _job_visible
    return _job_visible(conn, job_id)


def print_status(data: Path, job_id: str) -> dict:
    with connect(data) as conn:
        row = conn.execute("SELECT id, status, error, copies, media_id, created_at FROM jobs WHERE id=?", (job_id,)).fetchone()
        doc = None if row else conn.execute("SELECT id, status, error, copies, printer, created_at FROM mcp_docjobs WHERE id=?", (job_id,)).fetchone()
        if (row or doc) and not _actor_sees(conn, job_id):
            row = None
            doc = None
    if not row and not doc:
        return _fail("Задание не найдено.", status="UNKNOWN")
    source = dict(row or doc)
    verified = str(source.get("status") or "").casefold() == "owner_verified"
    return _ok(
        job=source,
        paper_out_confirmed=verified,
        status=source.get("status") or "UNKNOWN",
        note="" if not verified else "Владелец подтвердил физический выход. Это не статус очереди.",
    )


def print_cancel(data: Path, job_id: str) -> dict:
    with connect(data) as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not _actor_sees(conn, job_id):
            return _fail("Задание не найдено.", status="UNKNOWN")
        row = conn.execute("SELECT id, status FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row:
            if str(row["status"]).casefold() not in {"awaiting_confirmation", "confirmed", "queued", "prepared"}:
                return _ok(status=row["status"], cancelled=False)
            conn.execute("UPDATE jobs SET status=? WHERE id=?", ("CANCELLED", job_id))
            conn.execute("UPDATE print_tokens SET approved_at=NULL, execute_until=NULL, expires_at=? WHERE instr(job_ids, ?) > 0 AND used_at IS NULL", ("2000-01-01 00:00:00", job_id))
            conn.commit()
            return _ok(status="CANCELLED", cancelled=True)
        doc = conn.execute("SELECT id, status FROM mcp_docjobs WHERE id=?", (job_id,)).fetchone()
        if not doc:
            return _fail("Задание не найдено.", status="UNKNOWN")
        if str(doc["status"]).casefold() not in {"awaiting_confirmation", "confirmed", "queued", "prepared"}:
            return _ok(status=doc["status"], cancelled=False)
        conn.execute("UPDATE mcp_docjobs SET status=?, approved_at=NULL, execute_until=NULL, expires_at=? WHERE id=?", ("CANCELLED", "2000-01-01 00:00:00", job_id))
        conn.commit()
    return _ok(status="CANCELLED", cancelled=True)


def record_owner_verified(data: Path, job_ids: list[str], quote: str, operation_id: str, raster_hash: str, draft_id: str = "", revision: int = 0) -> dict:
    """Record the owner's paper-out acceptance. This never submits a job."""
    from studio.store import audit
    if not job_ids or not quote.strip():
        return _fail("Нужны задания и слова владельца.")
    with connect(data) as conn:
        rows = []
        for job_id in job_ids:
            row = conn.execute("SELECT id, status FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                return _fail("Задание не найдено.", job_id=job_id)
            status = str(row["status"])
            if status.casefold() != "owner_verified" and status != "SENT_TO_PRINTER":
                return _fail("Приёмка записывается только для задания, уже переданного в очередь.", job_id=job_id, status=status)
            rows.append((job_id, status))
        saved = []
        for job_id, status in rows:
            if status.casefold() == "owner_verified":
                saved.append(job_id)
                continue
            current = conn.execute(
                "UPDATE jobs SET status=? WHERE id=? AND status='SENT_TO_PRINTER'",
                ("owner_verified", job_id),
            )
            if current.rowcount != 1:
                conn.rollback()
                return _fail("Статус приёмки не записан.", job_id=job_id)
            audit(conn, "owner", "job.owner_verified", json.dumps({
                "job_id": job_id,
                "quote": quote[:180],
                "operation_id": operation_id,
                "raster_sha256": raster_hash,
                "draft_id": draft_id,
                "revision": revision,
                "reprinted": False,
            }, ensure_ascii=False)[:500])
            saved.append(job_id)
        conn.commit()
    return _ok(status="owner_verified", jobs=saved, paper_out_confirmed=True, reprinted=False)


def print_history(data: Path) -> dict:
    with connect(data) as conn:
        rows = []
        for row in conn.execute("SELECT id, created_at, media_id, copies, status, error FROM jobs UNION ALL SELECT id, created_at, printer, copies, status, error FROM mcp_docjobs ORDER BY created_at DESC LIMIT 30"):
            if _actor_sees(conn, row["id"]):
                rows.append(dict(row))
    return _ok(jobs=rows, paper_out_confirmed=False)


def dispatch(client_id: str, tool: str, args: dict) -> dict:
    data = data_dir()
    data.mkdir(parents=True, exist_ok=True)
    ACTOR.set(client_id or "")
    from studio.enhance import sweep_expired
    with connect(data) as conn:
        sweep_expired(conn)
    problem = _banned(args or {})
    if problem:
        result = _fail(problem)
    elif tool not in SCOPES:
        result = _fail("Неизвестный инструмент.")
    else:
        key = "".join(ch for ch in str((args or {}).get("idempotency_key") or "") if ch.isalnum() or ch in "-_")[:80]
        if key:
            # A legacy cache record has no verifiable owner. Never replay it.
            with connect(data) as conn:
                if conn.execute("SELECT 1 FROM mcp_idem WHERE key=?", (key,)).fetchone():
                    return _fail("Legacy idempotency key. Check history before retrying.")
            key = "v2:" + hashlib.sha256(json.dumps([client_id, key]).encode()).hexdigest()
        request_hash = _request_hash(tool, {k: v for k, v in (args or {}).items() if k != "idempotency_key"})
        with connect(data) as conn:
            prior = _idem_get(conn, key, tool, request_hash)
        if isinstance(prior, dict) and prior.get("conflict"):
            result = _fail("Этот ключ идемпотентности уже использован для другого запроса.")
        elif isinstance(prior, dict) and prior.get("operation_id"):
            result = prior
            result["duplicate"] = True
        else:
            result = _run(data, tool, args or {})
            if key and result.get("status") not in {"AWAITING_CONFIRMATION", "DRAFT", "PARTIAL"}:
                with connect(data) as conn:
                    _idem_put(conn, key, tool, request_hash, result)
    _log(data, client_id, tool, bool(result.get("ok")), str(result.get("error") or result.get("status") or "ok"))
    return result


def _run(data: Path, tool: str, args: dict) -> dict:
    if tool == "printers_list":
        return printers_list(data)
    if tool == "printer_status":
        return printer_status_tool(data, str(args.get("printer") or "tsc-te200"))
    if tool == "printer_capabilities":
        return capabilities(str(args.get("printer") or "tsc-te200"), data)
    if tool == "media_status":
        return media_status(data)
    if tool == "media_set":
        return media_set(data, args)
    if tool == "consumables_status":
        return consumables(data)
    if tool == "templates_list":
        return templates(data, str(args.get("shelf") or "work"))
    if tool == "template_get":
        return template_get(data, str(args.get("template_id") or ""))
    if tool == "template_preview":
        return template_preview(data, str(args.get("template_id") or ""))
    if tool == "template_create":
        return template_write(data, args, None)
    if tool == "template_update":
        return template_write(data, args, str(args.get("template_id") or ""))
    if tool == "label_create":
        return label_create(data, args)
    if tool == "label_layout":
        return label_layout(data, args)
    if tool == "label_update":
        return label_update(data, args)
    if tool == "label_preview":
        return label_preview(data, args)
    if tool == "label_validate":
        return label_validate(data, args)
    if tool == "label_batch_prepare":
        return label_batch(data, args)
    if tool == "document_search":
        return document_search(args)
    if tool == "document_get_metadata":
        return document_get(str(args.get("document_id") or ""))
    if tool == "document_preview":
        return document_preview(str(args.get("document_id") or ""), int(args.get("page") or 1))
    if tool == "document_prepare":
        return document_prepare(data, args)
    if tool == "print_prepare":
        return print_prepare(data, args)
    if tool == "print_execute":
        return print_execute(data, args)
    if tool == "print_status":
        return print_status(data, str(args.get("job_id") or ""))
    if tool == "print_cancel":
        return print_cancel(data, str(args.get("job_id") or ""))
    if tool == "print_history":
        return print_history(data)
    from studio import enhance
    if tool == "document_import":
        return enhance.document_import(data, args)
    if tool == "document_create":
        return enhance.document_create(data, args)
    if tool == "document_delete":
        return enhance.document_delete(data, args)
    if tool == "document_import_status":
        return enhance.document_import_status(data, args)
    if tool == "print_batch_create":
        return enhance.print_batch_create(data, args)
    if tool == "print_batch_preview":
        return enhance.print_batch_preview(data, args)
    if tool == "print_batch_prepare":
        return enhance.print_batch_prepare(data, args)
    if tool == "print_batch_execute":
        return enhance.print_batch_execute(data, args)
    if tool == "print_batch_status":
        return enhance.print_batch_status(data, args)
    if tool == "print_batch_cancel":
        return enhance.print_batch_cancel(data, args)
    if tool == "print_batch_list":
        return enhance.print_batch_list(data, args)
    if tool == "print_consent_refresh":
        return enhance.print_consent_refresh(data, args)
    if tool == "print_physical_confirm":
        return enhance.print_physical_confirm(data, args)
    return _fail("Инструмент не реализован.")


def approve_any(data: Path, token: str, phrase: str) -> str | None:
    """Human page confirmation for a label token or a document job. Does not print."""
    with connect(data) as conn:
        label = conn.execute("SELECT token FROM print_tokens WHERE token=?", (token,)).fetchone()
    if label:
        with connect(data) as conn:
            return approve_token(conn, token, phrase)
    with connect(data) as conn:
        row = conn.execute("SELECT * FROM mcp_docjobs WHERE id=?", (token,)).fetchone()
        if not row:
            return "Разрешение на печать не найдено."
        code = (row["confirm_code"] or "") if "confirm_code" in row.keys() else ""
        if code:
            if not phrase or not hmac.compare_digest(hashlib.sha256(phrase.encode()).digest(), hashlib.sha256(code.encode()).digest()):
                return "Код этого задания не совпал. Общая фраза больше не подтверждает чат."
        elif phrase != "ПЕЧАТАТЬ":
            return "Введите фразу «ПЕЧАТАТЬ». Страница сама её не подставляет."
        if row["used_at"]:
            return "Это разрешение уже использовано."
        if row["expires_at"] < now():
            return "Срок разрешения истёк."
        if row["approved_at"]:
            return None
        from studio.printflow import grace_minutes, plus_minutes
        stamp = now()
        conn.execute(
            "UPDATE mcp_docjobs SET approved_at=?, execute_until=?, status='CONFIRMED' WHERE id=? AND approved_at IS NULL AND used_at IS NULL",
            (stamp, plus_minutes(stamp, grace_minutes()), token),
        )
        conn.commit()
    return None


def approve_by_client(data: Path, token: str, client_id: str) -> str | None:
    """Record confirmation that arrived from the MCP client's own user card.

    The model has no tool that calls this. A matching client id is required,
    and the function does not submit the job to CUPS.
    """
    actor = (client_id or "")[:40]
    if not actor or not token:
        return "Подтверждение клиента не принято."
    with connect(data) as conn:
        row = conn.execute("SELECT * FROM print_tokens WHERE token=?", (token,)).fetchone()
        if row:
            if (row["client_id"] or "") != actor or (row["channel"] or "") != "mcp":
                return "Подтверждение не относится к этому клиенту."
            from studio.printflow import consent_block, stamp_approval
            if consent_block(row) is not None:
                return "Срок разрешения истёк или оно уже использовано."
            problem = stamp_approval(conn, token)
            return problem
        doc = conn.execute("SELECT * FROM mcp_docjobs WHERE id=?", (token,)).fetchone()
        if not doc or (doc["client_id"] or "") != actor:
            return "Подтверждение не относится к этому клиенту."
        from studio.printflow import consent_block, grace_minutes, plus_minutes
        if consent_block(doc) is not None:
            return "Срок разрешения истёк или оно уже использовано."
        if not doc["approved_at"]:
            stamp = now()
            conn.execute(
                "UPDATE mcp_docjobs SET approved_at=?, execute_until=?, status='CONFIRMED' WHERE id=? AND approved_at IS NULL AND used_at IS NULL",
                (stamp, plus_minutes(stamp, grace_minutes()), token),
            )
            conn.commit()
    return None
