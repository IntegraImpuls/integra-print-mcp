"""Isolated studio server. File transport only. Production USB and CUPS are not called."""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import io
import ipaddress
import json
import os
import secrets
import sqlite3
import subprocess
import tempfile
import urllib.error
import urllib.request
import uuid
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, redirect, request, send_file, send_from_directory
from PIL import Image, ImageOps
from werkzeug.security import generate_password_hash

from engine.formats import catalog, get_format, profile_for
from studio.assistant import apply_rules, probe, propose, raster_gap
from studio.batch import apply_map, read_table, sample_csv, sample_table, sample_xlsx, sequence
from studio.model import layout_empty, validate_document
from studio.printflow import (
    claim_token,
    issue_token,
    load_builders,
    physical_enabled,
    printer_status,
    readiness,
    review_minutes,
    submit_raw,
    transport,
)
from studio.render import prepare_asset, render_document
from studio.starter import library
from studio.rollstate import RollBusy, RollWriteError, read_installed, record_installed
from studio.store import add_job, audit, connect, get_template, list_templates, now, save_template

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
FONTS = STATIC / "fonts"
BANNED_BODY = {"tspl", "raw", "command", "bytes", "payload_b64"}
OFFICE = "office"
# Loopback only until the operator sets INTEGRA_PRINT_ALLOW.
# X-Forwarded-For is ignored. A forwarded header must not widen the allowlist.


def allowed_networks():
    nets = [
        ipaddress.ip_network("127.0.0.0/8"),
        ipaddress.ip_network("::1/128"),
    ]
    extra = os.environ.get("INTEGRA_PRINT_ALLOW", "")
    for part in extra.replace(";", ",").split(","):
        part = part.strip()
        if part:
            nets.append(ipaddress.ip_network(part, strict=False))
    return nets


def peer_address(value: str):
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        return ip.ipv4_mapped
    return ip


def ip_allowed(value: str) -> bool:
    ip = peer_address(value or "")
    return bool(ip is not None and any(ip in net for net in allowed_networks()))


def host_name(value: str) -> str:
    text = (value or "").strip().lower()
    if text.startswith("["):
        return text[1:].split("]", 1)[0]
    if text.count(":") == 1:
        return text.split(":", 1)[0]
    return text


def mcp_secret_ok(given: str) -> bool:
    secret = os.environ.get("STUDIO_MCP_SECRET", "")
    if not secret or not given:
        return False
    return hmac.compare_digest(
        hashlib.sha256(given.encode()).hexdigest(),
        hashlib.sha256(secret.encode()).hexdigest(),
    )


def host_allowed(value: str) -> bool:
    name = host_name(value)
    return name == "localhost" or ip_allowed(name)


def origin_matches(value: str) -> bool:
    parsed = urlparse(value)
    if parsed.scheme != request.scheme or not parsed.netloc:
        return False
    return parsed.netloc.lower() == request.host.lower() and host_allowed(request.host)


def create_app(data_dir: Path | None = None) -> Flask:
    data = Path(data_dir or os.environ.get("STUDIO_DATA") or ROOT / "var")
    data.mkdir(parents=True, exist_ok=True)
    app = Flask(__name__, static_folder=str(STATIC), static_url_path="/static")
    key_path = data / "session.key"
    if not key_path.exists():
        key_path.write_text(secrets.token_hex(32))
        key_path.chmod(0o600)
    app.secret_key = key_path.read_text().strip()
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=8 * 1024 * 1024)
    _bootstrap(data)

    def db():
        return connect(data)

    def user() -> str:
        return OFFICE

    def require() -> None:
        return None

    @app.before_request
    def network_gate():
        # remote_addr is the TCP peer. A forwarded header must not widen the allowlist.
        if not ip_allowed(request.remote_addr or ""):
            abort(403)
        if not host_allowed(request.host):
            abort(403)
        if request.method in {"GET", "HEAD", "OPTIONS"}:
            return None
        origin = request.headers.get("Origin")
        referer = request.headers.get("Referer")
        site = (request.headers.get("Sec-Fetch-Site") or "").lower()
        if origin:
            if origin == "null" or not origin_matches(origin):
                abort(403)
            return None
        if referer:
            if not origin_matches(referer):
                abort(403)
            return None
        if site in {"", "none", "same-origin"}:
            return None
        abort(403)

    def roll() -> str:
        return read_installed(data)

    def paused() -> bool:
        path = data / "queue.json"
        return bool(json.loads(path.read_text()).get("paused")) if path.is_file() else False

    def asset_file(asset_id: str) -> Path | None:
        if not asset_id or not asset_id.isalnum():
            return None
        folder = data / "assets"
        for path in folder.glob(asset_id + ".*"):
            if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                return path
        return None

    def guard_json():
        body = request.get_json(silent=True) or {}
        if BANNED_BODY.intersection(body):
            abort(400)
        return body

    def spool_image(img: Image.Image, doc: dict, copies: int, template_id: str, who: str) -> dict:
        if doc["media_id"] != roll():
            return {"ok": False, "status": 409, "error": "Макет не совпадает с записанным рулоном. Физическая отправка заблокирована.", "roll": roll(), "media_id": doc["media_id"]}
        if paused():
            return {"ok": False, "status": 409, "error": "Очередь на паузе. Сначала возобновите её."}
        if layout_empty(doc):
            return {"ok": False, "status": 409, "error": "Макет пустой. Печать заблокирована, пока на этикетке нет содержимого.", "print_block": "empty"}
        profile = profile_for(doc["media_id"])
        jobs = []
        spool = data / "spool"
        spool.mkdir(parents=True, exist_ok=True)
        build_label_job, bitmap_to_image = load_builders()
        status = "PREPARED" if physical_enabled() else "accepted_file"
        digest = ""
        for _ in range(max(1, min(50, int(copies)))):
            # Quantity is separate jobs. Each TSPL job prints one copy. SHIFT comes only from the profile.
            blob = build_label_job(
                img, doc["width_mm"], doc["height_mm"], 1,
                gap_mm=profile["gap_mm"], density=profile["density"], direction=profile["direction"],
                speed_ips=profile["speed_ips"], shift_x_dots=profile["shift_x_dots"], shift_y_dots=profile["shift_y_dots"],
                omit_gap=bool(profile.get("keep_calibrated_gap")),
                home_before_print=bool(profile.get("keep_calibrated_gap")),
            )
            back = bitmap_to_image(blob, img.width, img.height)
            if back.tobytes() != img.tobytes():
                return {"ok": False, "status": 422, "error": "Растр не совпал с BITMAP. Файл не записан."}
            digest = hashlib.sha256(blob).hexdigest()
            with db() as conn:
                job_id = add_job(conn, who, doc, 1, status, "", template_id)
            (spool / f"{job_id}.tspl").write_bytes(blob)
            img.save(spool / f"{job_id}.png")
            jobs.append({"id": job_id, "status": status, "physical": False, "raster_hash": digest})
        note = "Файл подготовлен в изолированную очередь. На принтер ничего не ушло."
        if physical_enabled():
            note = "Задание подготовлено. На принтер ещё ничего не ушло."
        return {"ok": True, "jobs": jobs, "note": note, "raster_hash": digest}

    def legacy_proxy():
        base = os.environ.get("STUDIO_LEGACY", "").rstrip("/")
        if not base.startswith("http://127.0.0.1:") and not base.startswith("http://localhost:"):
            abort(404)
        url = base + request.full_path
        headers = {}
        for key in ("Authorization", "Content-Type", "Accept"):
            value = request.headers.get(key)
            if value:
                headers[key] = value
        payload = request.get_data() if request.method not in {"GET", "HEAD"} else None
        outgoing = urllib.request.Request(url, data=payload, headers=headers, method=request.method)
        try:
            with urllib.request.urlopen(outgoing, timeout=60) as response:
                body = response.read()
                mime = response.headers.get("Content-Type")
                code = response.status
        except urllib.error.HTTPError as exc:
            body = exc.read()
            mime = exc.headers.get("Content-Type") if exc.headers else None
            code = exc.code
        except (OSError, urllib.error.URLError):
            return jsonify({"ok": False, "error": "Прежний сервис печати сейчас недоступен."}), 502
        return app.response_class(body, status=code, mimetype=mime)

    @app.get("/health")
    def health():
        if physical_enabled() and os.environ.get("STUDIO_LEGACY"):
            return legacy_proxy()
        return jsonify({"ok": True, "service": "integra-print-studio", "transport": transport(), "physical_print": physical_enabled(), "product": "Integra Print MCP"})

    @app.get("/metrics")
    def metrics():
        if os.environ.get("STUDIO_LEGACY"):
            return legacy_proxy()
        abort(404)

    @app.route("/api/v1/<path:rest>", methods=["GET", "POST", "PUT", "DELETE"])
    def legacy_api(rest):
        return legacy_proxy()

    @app.post("/login")
    def login():
        if os.environ.get("STUDIO_LEGACY"):
            return legacy_proxy()
        abort(404)

    @app.get("/login")
    def login_page():
        return redirect("/", code=302)

    @app.post("/logout")
    def logout():
        abort(404)

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/api/session")
    def api_session():
        return jsonify({"shared": True, "user": None, "name": None, "role": None})

    @app.post("/api/password")
    def api_password():
        abort(404)

    @app.get("/api/home")
    def api_home():
        require()
        fmt = get_format(roll())
        device = printer_status(roll())
        with db() as conn:
            templates = [item for item in list_templates(conn) if not item.get("archive")]
            jobs = [dict(row) for row in conn.execute("SELECT id, created_at, user, template_name, media_id, copies, status FROM jobs ORDER BY created_at DESC LIMIT 8")]
        return jsonify({
            "user": None,
            "mode": transport(),
            "roll": {"id": roll(), "title": fmt["short_ru"] if fmt else roll(), "live": physical_enabled()},
            "printer": device,
            "queue": {"paused": paused(), "physical": physical_enabled(), "message": device["queue_message"]},
            "recent_templates": templates[:8],
            "favorites": [item for item in templates if item["favorite"]][:8],
            "recent_jobs": jobs,
        })

    @app.get("/api/formats")
    def api_formats():
        require()
        info = catalog()
        # Registration numbers stay available to both users, in diagnostics, not as editable print controls.
        return jsonify({"formats": info["formats"], "recorded_roll": roll()})

    @app.post("/api/roll")
    def api_roll():
        require()
        body = guard_json()
        fmt = get_format(body.get("media_id"))
        if not fmt:
            return jsonify({"ok": False, "error": "Неизвестный рулон."}), 400
        try:
            saved = record_installed(data, fmt["id"], user(), "roll.record")
        except RollBusy as exc:
            return jsonify({"ok": False, "error": str(exc), "sent_to_printer": False}), 409
        except RollWriteError as exc:
            return jsonify({"ok": False, "error": str(exc), "sent_to_printer": False}), 500
        return jsonify({
            "ok": True,
            "media_id": saved["installed_media_id"],
            "previous_media_id": saved["previous_media_id"],
            "voided_permissions": saved["voided_permissions"],
            "sent_to_printer": False,
            "sensor_measured": False,
            "note": "Рулон записан. Команда на принтер не уходила.",
        })

    @app.post("/api/queue")
    def api_queue():
        require()
        body = guard_json()
        action = body.get("action")
        phrase = body.get("phrase") or ""
        if action == "pause" and phrase == "ПРИОСТАНОВИТЬ":
            (data / "queue.json").write_text(json.dumps({"paused": True}))
        elif action == "resume" and phrase == "ВОЗОБНОВИТЬ ПЕЧАТЬ":
            (data / "queue.json").write_text(json.dumps({"paused": False}))
        else:
            return jsonify({"ok": False, "error": "Нужна точная фраза подтверждения."}), 400
        return jsonify({"ok": True, "paused": paused(), "cups": False})

    @app.post("/api/maintenance")
    def api_maintenance():
        require()
        body = guard_json()
        action = body.get("action")
        if action in {"calibrate", "feed", "test", "restore"}:
            return jsonify({"ok": False, "error": "Это действие двигает принтер. В тестовой версии оно выключено.", "sent": False}), 403
        return jsonify({"ok": False, "error": "Неизвестное действие."}), 400

    @app.get("/api/templates")
    def api_templates():
        require()
        with db() as conn:
            rows = list_templates(conn, include_deleted=request.args.get("trash") == "1")
        if request.args.get("trash") == "1":
            rows = [row for row in rows if row.get("deleted_at")]
        shelf = request.args.get("shelf") or "work"
        if shelf == "archive":
            rows = [row for row in rows if row.get("archive")]
        elif shelf != "all":
            rows = [row for row in rows if not row.get("archive")]
        return jsonify({"templates": rows, "shelf": shelf})

    @app.post("/api/templates")
    def api_template_create():
        require()
        body = guard_json()
        doc, errors = validate_document(body.get("document") or {})
        if errors and doc is None:
            return jsonify({"ok": False, "errors": errors}), 400
        with db() as conn:
            saved = save_template(conn, doc, user())
        return jsonify({"ok": True, "template": saved, "warnings": errors})

    @app.get("/api/templates/<template_id>")
    def api_template_one(template_id):
        require()
        with db() as conn:
            item = get_template(conn, template_id)
        if not item:
            abort(404)
        return jsonify(item)

    @app.put("/api/templates/<template_id>")
    def api_template_save(template_id):
        require()
        body = guard_json()
        doc, errors = validate_document(body.get("document") or {})
        if doc is None:
            return jsonify({"ok": False, "errors": errors}), 400
        try:
            with db() as conn:
                saved = save_template(conn, doc, user(), template_id, body.get("revision"))
        except RuntimeError:
            return jsonify({"ok": False, "error": "Шаблон уже изменён другим человеком. Откройте его версию и решите, что оставить."}), 409
        except KeyError:
            abort(404)
        return jsonify({"ok": True, "template": saved, "warnings": errors})

    @app.post("/api/templates/<template_id>/copy")
    def api_template_copy(template_id):
        require()
        with db() as conn:
            item = get_template(conn, template_id)
            if not item:
                abort(404)
            doc = item["document"]
            doc["name"] = doc["name"] + " — копия"
            saved = save_template(conn, doc, user())
        return jsonify({"ok": True, "template": saved})

    @app.post("/api/templates/<template_id>/favorite")
    def api_favorite(template_id):
        require()
        with db() as conn:
            row = conn.execute("SELECT favorite FROM templates WHERE id=?", (template_id,)).fetchone()
            if not row:
                abort(404)
            conn.execute("UPDATE templates SET favorite=? WHERE id=?", (0 if row["favorite"] else 1, template_id))
            conn.commit()
        return jsonify({"ok": True})

    @app.delete("/api/templates/<template_id>")
    def api_template_delete(template_id):
        require()
        with db() as conn:
            conn.execute("UPDATE templates SET deleted_at=? WHERE id=? AND deleted_at IS NULL", (now(), template_id))
            audit(conn, user(), "template.trash", template_id)
            conn.commit()
        return jsonify({"ok": True})

    @app.post("/api/templates/<template_id>/restore")
    def api_template_restore(template_id):
        require()
        with db() as conn:
            conn.execute("UPDATE templates SET deleted_at=NULL WHERE id=?", (template_id,))
            conn.commit()
        return jsonify({"ok": True})

    @app.get("/api/templates/<template_id>/versions")
    def api_versions(template_id):
        require()
        with db() as conn:
            rows = [dict(row) for row in conn.execute("SELECT id, saved_by, saved_at FROM template_versions WHERE template_id=? ORDER BY saved_at DESC", (template_id,))]
        return jsonify({"versions": rows})

    @app.post("/api/templates/<template_id>/versions/<version_id>/restore")
    def api_version_restore(template_id, version_id):
        require()
        with db() as conn:
            row = conn.execute("SELECT payload FROM template_versions WHERE id=? AND template_id=?", (version_id, template_id)).fetchone()
            if not row:
                abort(404)
            doc, _errors = validate_document(json.loads(row["payload"]))
            saved = save_template(conn, doc, user(), template_id, None)
        return jsonify({"ok": True, "template": saved})

    @app.get("/api/templates/<template_id>/thumb")
    def api_thumb(template_id):
        require()
        with db() as conn:
            item = get_template(conn, template_id)
        if not item:
            abort(404)
        cache = data / "thumbs" / f"{template_id}-{item['revision']}.png"
        if not cache.is_file():
            cache.parent.mkdir(parents=True, exist_ok=True)
            img, _report = render_document(item["document"], {}, FONTS, asset_file, data / "user-fonts")
            plate = img.convert("L")
            if layout_empty(item["document"]):
                from PIL import ImageDraw
                draw = ImageDraw.Draw(plate)
                draw.rectangle((1, 1, plate.width - 2, plate.height - 2), outline=0, width=4)
                draw.text((12, 12), "ПУСТО", fill=0)
            preview = plate.resize((max(1, plate.width // 4), max(1, plate.height // 4)), Image.Resampling.NEAREST)
            preview.save(cache)
        return send_file(cache, mimetype="image/png")

    @app.get("/api/templates/<template_id>/export")
    def api_export(template_id):
        require()
        with db() as conn:
            item = get_template(conn, template_id)
        if not item:
            abort(404)
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as archive:
            archive.writestr("template.json", json.dumps(item["document"], ensure_ascii=False, indent=2))
            archive.writestr("FONTS.txt", (FONTS / "LICENSES.txt").read_text())
            for obj in item["document"].get("objects") or []:
                path = asset_file(obj.get("asset_id") or "")
                if path:
                    archive.write(path, "assets/" + path.name)
        raw.seek(0)
        return send_file(raw, mimetype="application/zip", as_attachment=True, download_name="template.vps.zip")

    @app.post("/api/templates/import")
    def api_import():
        require()
        upload = request.files.get("file")
        if not upload:
            return jsonify({"ok": False, "error": "Нет файла."}), 400
        if upload.filename.lower().endswith(".json"):
            doc, errors = validate_document(json.loads(upload.read().decode()))
        else:
            with zipfile.ZipFile(io.BytesIO(upload.read())) as archive:
                doc, errors = validate_document(json.loads(archive.read("template.json")))
        if doc is None:
            return jsonify({"ok": False, "errors": errors}), 400
        with db() as conn:
            saved = save_template(conn, doc, user())
        return jsonify({"ok": True, "template": saved})

    @app.post("/api/drafts")
    def api_draft_save():
        require()
        body = guard_json()
        template_id = str(body.get("template_id") or "new")[:40]
        with db() as conn:
            conn.execute(
                "INSERT INTO drafts (user, template_id, payload, updated_at) VALUES (?, ?, ?, ?) ON CONFLICT(user, template_id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
                (user(), template_id, json.dumps(body.get("document") or {}), now()),
            )
            conn.commit()
        return jsonify({"ok": True})

    @app.get("/api/drafts/<template_id>")
    def api_draft_get(template_id):
        require()
        with db() as conn:
            row = conn.execute("SELECT payload, updated_at FROM drafts WHERE user=? AND template_id=?", (user(), template_id)).fetchone()
        if not row:
            return jsonify({"draft": None})
        return jsonify({"draft": {"document": json.loads(row["payload"]), "updated_at": row["updated_at"]}})

    @app.post("/api/code-preview")
    def api_code_preview():
        require()
        body = guard_json()
        from studio.codes import render_code
        from studio.render import load_font
        font = load_font(FONTS, "PT Sans", float(body.get("human_pt") or 8), False, False)
        sprite, _encoded, error = render_code(
            str(body.get("symbology") or "code128"),
            str(body.get("value") or ""),
            int(body.get("module_dots") or 2),
            max(8, int(round(float(body.get("w_mm") or 20) * 8))),
            max(8, int(round(float(body.get("h_mm") or 12) * 8))),
            str(body.get("ecc") or "M"),
            str(body.get("qr_mode") or "text"),
            bool(body.get("human")),
            float(body.get("human_pt") or 8),
            str(body.get("human_pos") or "bottom"),
            font,
        )
        if sprite is None:
            return jsonify({"ok": False, "error": error}), 422
        raw = io.BytesIO()
        sprite.convert("L").save(raw, format="PNG")
        return jsonify({"ok": True, "png": base64.b64encode(raw.getvalue()).decode()})

    @app.post("/api/render")
    def api_render():
        require()
        body = guard_json()
        doc, errors = validate_document(body.get("document") or {})
        if doc is None:
            return jsonify({"ok": False, "errors": errors}), 400
        img, report = render_document(doc, body.get("data") or {}, FONTS, asset_file, data / "user-fonts")
        raw = io.BytesIO()
        img.convert("L").save(raw, format="PNG")
        report.update(readiness(doc, errors, report, roll()))
        report.update({"ok": not report["errors"], "png": base64.b64encode(raw.getvalue()).decode(), "validation": errors})
        return jsonify(report)

    @app.post("/api/prepare")
    def api_prepare():
        require()
        body = guard_json()
        doc, errors = validate_document(body.get("document") or {})
        if doc is None:
            return jsonify({"ok": False, "errors": errors}), 400
        if doc["media_id"] != roll():
            fmt = get_format(doc["media_id"])
            roll_fmt = get_format(roll())
            return jsonify({
                "ok": False,
                "error": "Печать заблокирована: записанный рулон и макет разного размера. Редактирование по-прежнему доступно.",
                "roll": roll(),
                "roll_title": roll_fmt["short_ru"] if roll_fmt else roll(),
                "media_id": doc["media_id"],
                "media_title": fmt["short_ru"] if fmt else doc["media_id"],
                "edit_allowed": True,
                "print_block": "roll",
                "remedy": "Запишите рулон этого размера или откройте макет под установленный рулон.",
            }), 409
        if layout_empty(doc):
            return jsonify({"ok": False, "error": "Макет пустой. Печать заблокирована, пока на этикетке нет содержимого.", "print_block": "empty", "edit_allowed": True}), 409
        key = "".join(ch for ch in str(body.get("client_key") or "") if ch.isalnum() or ch in "-_")[:64]
        if len(key) < 8:
            key = ""
        if key:
            with db() as conn:
                prior = conn.execute("SELECT payload FROM prepare_keys WHERE user=? AND client_key=?", (user(), key)).fetchone()
            if prior:
                saved = json.loads(prior["payload"])
                saved["duplicate"] = True
                saved["note"] = "Повтор той же подготовки не создал новое задание. На принтер ничего не ушло."
                return jsonify(saved)
        img, report = render_document(doc, body.get("data") or {}, FONTS, asset_file, data / "user-fonts")
        if report["errors"] or errors:
            return jsonify({"ok": False, "error": "Макет не готов к подготовке.", "warnings": report["warnings"], "errors": report["errors"] + errors}), 422
        result = spool_image(img, doc, int(body.get("copies") or 1), str(body.get("template_id") or ""), user())
        channel = "mcp" if mcp_secret_ok(request.headers.get("X-Studio-Mcp", "")) else "web"
        if result.get("ok") and physical_enabled():
            with db() as conn:
                result["print_token"] = issue_token(
                    conn,
                    [job["id"] for job in result["jobs"]],
                    result["raster_hash"],
                    channel=channel,
                    draft_id=str(body.get("draft_id") or "") if channel == "mcp" else "",
                    revision=int(body.get("revision") or 0) if channel == "mcp" else 0,
                    copies=len(result["jobs"]),
                    printer="tsc-te200",
                )
                if channel == "mcp":
                    for job in result["jobs"]:
                        conn.execute("UPDATE jobs SET status=? WHERE id=?", ("AWAITING_CONFIRMATION", job["id"]))
                    conn.commit()
            if channel == "mcp":
                result["confirm_path"] = "/print/confirm/" + result["print_token"]
                result["status_name"] = "AWAITING_CONFIRMATION"
                result["note"] = "Задание подготовлено. Печать начнётся только после подтверждения на внутренней странице. Аргумент инструмента печать не разрешает."
            else:
                result["note"] = "Задание подготовлено. На принтер ещё ничего не ушло. Для печати нужна фраза «ПЕЧАТАТЬ»."
        if key and result.get("ok"):
            stored = dict(result)
            stored.pop("print_token", None)
            with db() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO prepare_keys (user, client_key, payload, created_at) VALUES (?, ?, ?, ?)",
                    (user(), key, json.dumps(stored, ensure_ascii=False), now()),
                )
                conn.commit()
        return jsonify(result), result.get("status", 200)

    def confirm_cookie(value: str) -> str:
        secret = os.environ.get("STUDIO_MCP_SECRET", "")
        if not secret:
            return ""
        return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()

    def page_language() -> str:
        from studio.i18n import language
        return language(request.headers.get("Accept-Language", ""), request.args.get("lang", ""))

    def render_shell(lang: str, group: str, body: str, preview: str, dialog: str):
        from studio.i18n import client_pack, text
        shell = (ROOT / "studio" / "confirm_page.html").read_text(encoding="utf-8")
        payload = json.dumps(client_pack(lang), ensure_ascii=False).replace("<", "\\u003c")
        page = (
            shell.replace("@@BODY@@", body)
            .replace("@@PREVIEW@@", preview)
            .replace("@@DIALOG@@", dialog)
            .replace("@@LANG@@", lang)
            .replace("@@TITLE@@", html.escape(text(lang, group, "document_title")))
            .replace("@@HEADER@@", html.escape(text(lang, group, "header")))
            .replace("@@THEME@@", html.escape(text(lang, group, "theme") if group == "confirm" else text(lang, "confirm", "theme")))
            .replace("@@I18N@@", payload)
        )
        return app.response_class(page, mimetype="text/html")

    @app.route("/print/confirm/<token>", methods=["GET", "POST"])
    def print_confirm(token):
        require()
        from studio.i18n import text as ui_text
        lang = page_language()

        def tr(key: str, **values: object) -> str:
            return ui_text(lang, "confirm", key, **values)

        if not token or len(token) > 80 or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_" for ch in token):
            abort(404)
        with db() as conn:
            row = conn.execute("SELECT * FROM print_tokens WHERE token=?", (token,)).fetchone()
            doc_row = None if row else conn.execute("SELECT * FROM mcp_docjobs WHERE id=?", (token,)).fetchone()
        if not row and not doc_row:
            abort(404)
        message = ""
        if request.method == "POST":
            from studio.mcpapi import approve_any
            current_code = ""
            source = row or doc_row
            if source is not None and "confirm_code" in source.keys():
                current_code = source["confirm_code"] or ""
            if request.headers.get("X-Studio-Mcp"):
                message = tr("err_mcp_header")
            elif current_code:
                expected = confirm_cookie(token)
                given = request.cookies.get("integra_confirm", "")
                if not expected or not given or not hmac.compare_digest(given, expected):
                    message = tr("err_open_browser")
                else:
                    message = approve_any(data, token, (request.form.get("phrase") or "").strip()) or ""
            else:
                message = approve_any(data, token, (request.form.get("phrase") or "").strip()) or ""
            with db() as conn:
                row = conn.execute("SELECT * FROM print_tokens WHERE token=?", (token,)).fetchone()
                doc_row = None if row else conn.execute("SELECT * FROM mcp_docjobs WHERE id=?", (token,)).fetchone()
        current = row or doc_row
        done = bool(current["approved_at"])
        if row:
            job_id = (row["job_ids"] or "").split(",")[0]
            printer_name = row["printer"] or "tsc-te200"
            copies = row["copies"] or 1
            revision = row["revision"] or 0
            digest = row["payload_hash"]
            expires = row["expires_at"]
        else:
            job_id = doc_row["id"]
            printer_name = doc_row["printer"]
            copies = doc_row["copies"]
            revision = 0
            digest = doc_row["payload_hash"]
            expires = doc_row["expires_at"]
        cards = []
        batch_name = ""
        batch_total = int(copies)
        if row:
            from studio.enhance import confirmation_cards
            with db() as conn:
                cards = confirmation_cards(conn, row)
            if cards:
                batch_name = cards[0].get("batch_name") or ""
                batch_total = int(cards[0].get("total") or copies)
        if not cards:
            cards = [{"job_id": job_id, "copies": int(copies), "caption": tr("preview_label")}]
        thumb = f"/api/jobs/{job_id}/thumb" if job_id.isalnum() else ""
        code = ""
        if current is not None and "confirm_code" in current.keys():
            code = current["confirm_code"] or ""
        confirmed = done and not message
        execute_until = ""
        if current is not None and "execute_until" in current.keys() and current["execute_until"]:
            execute_until = str(current["execute_until"])
        facts = (
            "<p class=\"meta\">"
            + html.escape(tr("facts", printer=str(printer_name), copies=int(batch_total), revision=int(revision), expires=str(expires)))
            + "</p>"
        )
        if execute_until:
            facts += "<p class=\"meta\">" + html.escape(tr("execute_until", until=execute_until)) + "</p>"
        title = tr("title_batch") if len(cards) > 1 else tr("title_one")
        if batch_name:
            title += " — " + batch_name
        parts = [f"<h1>{html.escape(title)}</h1>"]
        if len(cards) > 1:
            parts.append("<ul class=\"meta\">")
            for card in cards:
                parts.append(
                    f"<li>{html.escape(tr('card_copies', caption=str(card['caption']), copies=int(card['copies'])))}</li>"
                )
            parts.append(f"</ul><p class=\"meta\">{html.escape(tr('total_copies', copies=int(batch_total)))}</p>")
        if confirmed:
            parts.append(
                "<div class=\"success-banner\" id=\"success-banner\">"
                f"<p class=\"success-line\">{html.escape(tr('confirmed'))}</p>"
                f"<p class=\"success-line\">{html.escape(tr('return_to_chat'))}</p>"
                "</div>"
            )
            parts.append(facts)
            parts.append(f"<p class=\"muted\">{html.escape(tr('does_not_print'))}</p>")
        else:
            parts.append(facts)
            if code:
                parts.append(
                    "<div class=\"code-cluster\">"
                    f"<p class=\"code-caption\" id=\"code-caption\">{html.escape(tr('code_caption'))}</p>"
                    "<div class=\"code-row\">"
                    f"<p id=\"job-code\" class=\"job-code\" tabindex=\"0\" aria-labelledby=\"code-caption\">{html.escape(code)}</p>"
                    "<button type=\"button\" id=\"copy-code\" class=\"primary copy-btn\">"
                    "<svg class=\"copy-icon\" viewBox=\"0 0 24 24\" width=\"22\" height=\"22\" aria-hidden=\"true\" focusable=\"false\">"
                    "<rect x=\"8\" y=\"8\" width=\"12\" height=\"12\" rx=\"1.5\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"></rect>"
                    "<path d=\"M6 16H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"></path>"
                    "</svg>" + html.escape(tr("copy_code")) + "</button></div>"
                    "<p id=\"copy-status\" class=\"copy-status\" role=\"status\" aria-live=\"polite\"></p>"
                    f"<p class=\"hint\">{html.escape(tr('hint_code'))}</p>"
                    "</div>"
                )
                field_label = tr("field_code")
            else:
                parts.append(f"<p class=\"hint\">{html.escape(tr('hint_legacy'))}</p>")
                field_label = tr("field_phrase")
            parts.append(
                "<form method=\"post\" class=\"confirm-form\" id=\"confirm-form\">"
                f"<label for=\"phrase\">{html.escape(field_label)}"
                "<input id=\"phrase\" name=\"phrase\" autocomplete=\"off\" autocapitalize=\"off\" "
                "autocorrect=\"off\" spellcheck=\"false\" enterkeyhint=\"done\"></label>"
                f"<button type=\"submit\" class=\"primary\">{html.escape(tr('submit'))}</button>"
                "</form>"
            )
            if message:
                parts.append(f"<p class=\"err\" id=\"confirm-state\">{html.escape(message)}</p>")
            else:
                parts.append(f"<p class=\"quiet\" id=\"confirm-state\">{html.escape(tr('not_yet'))}</p>")
            parts.append(f"<p class=\"muted\">{html.escape(tr('does_not_print'))}</p>")
            parts.append(
                "<details class=\"facts\"><summary>" + html.escape(tr("details")) + "</summary>"
                f"<p>{html.escape(tr('payload_hash', hash=str(digest)))}</p>"
                f"<p>{html.escape(tr('permission_once', expires=str(expires)))}</p></details>"
            )
        preview = ""
        dialog = ""
        frames = []
        for card in cards:
            card_id = str(card.get("job_id") or "")
            if not card_id.isalnum():
                continue
            safe_thumb = html.escape(f"/api/jobs/{card_id}/thumb", quote=True)
            frames.append(
                "<aside class=\"preview-card\">"
                f"<p class=\"code-caption\">{html.escape(tr('preview_caption', caption=str(card.get('caption') or tr('preview_label')), copies=int(card.get('copies') or 1)))}</p>"
                f"<img class=\"preview-frame\" alt=\"{html.escape(tr('preview_alt'))}\" src=\"{safe_thumb}\"></aside>"
            )
        if frames:
            preview = "".join(frames)
        elif thumb:
            safe_thumb = html.escape(thumb, quote=True)
            preview = (
                "<aside class=\"preview-card\">"
                f"<p class=\"code-caption\">{html.escape(tr('preview_label'))}</p>"
                "<button type=\"button\" class=\"preview-open\" id=\"preview-open\" aria-haspopup=\"dialog\">"
                f"<img class=\"preview-frame\" alt=\"{html.escape(tr('preview_alt_zoom'))}\" src=\"{safe_thumb}\">"
                f"<span class=\"preview-hint\">{html.escape(tr('enlarge'))}</span></button></aside>"
            )
            dialog = (
                "<dialog id=\"label-zoom\" class=\"label-zoom\">"
                f"<div class=\"zoom-bar\"><form method=\"dialog\"><button type=\"submit\" class=\"primary\">{html.escape(tr('close'))}</button></form></div>"
                "<div class=\"zoom-scroll\">"
                f"<img alt=\"{html.escape(tr('zoomed_alt'))}\" src=\"{safe_thumb}\"></div></dialog>"
            )
        response = render_shell(lang, "confirm", "".join(parts), preview, dialog)
        if code:
            response.set_cookie(
                "integra_confirm",
                confirm_cookie(token),
                httponly=True,
                samesite="Strict",
                path="/print/confirm/" + token,
                max_age=review_minutes() * 60,
            )
        return response

    @app.route("/print/accept/<token>", methods=["GET", "POST"])
    def print_accept(token):
        require()
        from studio.i18n import text as ui_text
        lang = page_language()

        def tr(key: str, **values: object) -> str:
            return ui_text(lang, "status", key, **values)

        if not token or len(token) > 80 or any(ch not in "abcdef0123456789" for ch in token):
            abort(404)
        with db() as conn:
            row = conn.execute("SELECT * FROM physical_accepts WHERE token=?", (token,)).fetchone()
        if not row:
            abort(404)
        message = ""
        if request.method == "POST":
            if request.headers.get("X-Studio-Mcp"):
                message = tr("err_mcp_header")
            else:
                expected_cookie = confirm_cookie("accept:" + token)
                given = request.cookies.get("vps_accept", "")
                if not expected_cookie or not given or not hmac.compare_digest(given, expected_cookie):
                    message = tr("err_open_browser")
                else:
                    from studio.enhance import apply_physical_accept
                    message = apply_physical_accept(
                        data,
                        token,
                        (request.form.get("phrase") or "").strip(),
                        request.form.get("received") or "",
                        request.form.get("defect") or "",
                        "lan:" + (request.remote_addr or ""),
                    ) or ""
            with db() as conn:
                row = conn.execute("SELECT * FROM physical_accepts WHERE token=?", (token,)).fetchone()
        done = bool(row["used_at"])
        expected = int(row["expected_copies"] or 0)
        received = row["received"]
        parts = [f"<h1>{html.escape(tr('title'))}</h1>"]
        parts.append(f"<p class=\"meta\">{html.escape(tr('expected', expected=expected))}</p>")
        if done and not message:
            got = int(received or 0)
            recorded = tr("recorded", received=got, expected=expected)
            if got < expected:
                recorded = recorded + " " + tr("partial")
            parts.append(
                "<div class=\"success-banner\" id=\"success-banner\">"
                f"<p class=\"success-line\">{html.escape(recorded)}</p>"
                "</div>"
            )
            if row["defect"]:
                parts.append(f"<p class=\"meta\">{html.escape(tr('defect', defect=row['defect']))}</p>")
            parts.append(f"<p class=\"muted\">{html.escape(tr('no_reprint'))}</p>")
        else:
            parts.append(f"<p class=\"hint\">{html.escape(tr('hint'))} «ПРИНЯТО».</p>")
            parts.append(
                "<form method=\"post\" class=\"confirm-form\" id=\"accept-form\">"
                f"<label for=\"phrase\">{html.escape(tr('field_phrase'))}"
                "<input id=\"phrase\" name=\"phrase\" autocomplete=\"off\" autocapitalize=\"off\" "
                "autocorrect=\"off\" spellcheck=\"false\" enterkeyhint=\"next\"></label>"
                f"<label for=\"received\">{html.escape(tr('field_received'))}"
                "<input id=\"received\" name=\"received\" inputmode=\"numeric\" autocomplete=\"off\"></label>"
                f"<label for=\"defect\">{html.escape(tr('field_defect'))}"
                "<input id=\"defect\" name=\"defect\" maxlength=\"180\" autocomplete=\"off\"></label>"
                f"<button type=\"submit\" class=\"primary\">{html.escape(tr('submit'))}</button>"
                "</form>"
            )
            if message:
                parts.append(f"<p class=\"err\" id=\"confirm-state\">{html.escape(message)}</p>")
            else:
                parts.append(f"<p class=\"quiet\" id=\"confirm-state\">{html.escape(tr('not_recorded'))}</p>")
        response = render_shell(lang, "status", "".join(parts), "", "")
        response.set_cookie(
            "vps_accept",
            confirm_cookie("accept:" + token),
            httponly=True,
            samesite="Strict",
            path="/print/accept/" + token,
            max_age=review_minutes() * 60,
        )
        return response

    @app.post("/api/print")
    def api_print():
        require()
        if not physical_enabled():
            return jsonify({"ok": False, "error": "Физическая печать в тестовой версии отключена.", "sent": False}), 403
        body = guard_json()
        if body.get("confirmed") is True and not body.get("token"):
            return jsonify({"ok": False, "error": "Флаг подтверждения сам по себе печать не разрешает.", "sent": False}), 403
        usb = os.path.exists(os.environ.get("USB_NODE", "/dev/usb/lp2"))
        if os.environ.get("STUDIO_LP_IS_TEST") != "1" and not usb:
            return jsonify({"ok": False, "error": "TSC TE200 не виден на USB. Задание не отправлено.", "sent": False}), 409
        with db() as conn:
            claimed = claim_token(conn, str(body.get("token") or ""), str(body.get("phrase") or ""))
        if isinstance(claimed, str):
            return jsonify({"ok": False, "error": claimed, "sent": False}), 403
        job_ids, digest = claimed
        sent = []
        for job_id in job_ids:
            tspl = data / "spool" / f"{job_id}.tspl"
            file_hash = hashlib.sha256(tspl.read_bytes()).hexdigest() if tspl.is_file() else ""
            if file_hash != digest:
                with db() as conn:
                    conn.execute("UPDATE jobs SET status=?, error=? WHERE id=?", ("FAILED", "Растр изменился после разрешения.", job_id))
                    conn.commit()
                return jsonify({"ok": False, "error": "Макет изменился после разрешения. Печать остановлена и не повторяется.", "sent": sent}), 409
            code, detail = submit_raw(tspl, job_id)
            status = "SENT_TO_PRINTER" if code == 0 else "FAILED"
            with db() as conn:
                conn.execute("UPDATE jobs SET status=?, error=? WHERE id=?", (status, "" if code == 0 else detail, job_id))
                conn.commit()
            sent.append({"id": job_id, "status": status})
            if code != 0:
                return jsonify({"ok": False, "error": "Очередь не приняла задание. Автоматического повтора нет.", "detail": detail, "sent": sent}), 502
        return jsonify({
            "ok": True,
            "sent": True,
            "physical_confirmation": False,
            "jobs": sent,
            "note": "Задание передано в очередь TSC-TE200-RAW. Выход бумаги этим ответом не подтверждается.",
        })

    @app.post("/api/batch/inspect")
    def api_batch_inspect():
        require()
        upload = request.files.get("file")
        if not upload:
            return jsonify({"ok": False, "error": "Нет таблицы."}), 400
        try:
            table = read_table(upload.read(), upload.filename or "table.csv")
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        return jsonify({"ok": True, **table})

    @app.post("/api/batch/prepare")
    def api_batch_prepare():
        require()
        body = guard_json()
        if not body.get("confirm"):
            return jsonify({"ok": False, "error": "Сначала подтвердите количество этикеток."}), 400
        doc, errors = validate_document(body.get("document") or {})
        if doc is None:
            return jsonify({"ok": False, "errors": errors}), 400
        if doc["media_id"] != roll():
            return jsonify({"ok": False, "error": "Макет не совпадает с записанным рулоном.", "roll": roll()}), 409
        rows = body.get("rows") or []
        made = []
        failed = []
        for row in rows:
            if not row.get("selected", True):
                continue
            img, report = render_document(doc, row.get("data") or {}, FONTS, asset_file, data / "user-fonts")
            if report["errors"]:
                failed.append({"row": row.get("row"), "warnings": report["warnings"]})
                continue
            result = spool_image(img, doc, int(row.get("copies") or 1), str(body.get("template_id") or ""), user())
            if not result.get("ok"):
                return jsonify(result), result.get("status", 422)
            made.extend(result["jobs"])
        if failed and not made:
            return jsonify({"ok": False, "failed": failed}), 422
        return jsonify({"ok": True, "jobs": made, "failed": failed, "physical": False})

    @app.post("/api/sequence")
    def api_sequence():
        require()
        body = guard_json()
        try:
            rows = sequence(str(body.get("prefix") or ""), int(body.get("start") or 1), int(body.get("step") or 1), int(body.get("count") or 1))
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        return jsonify({"ok": True, "rows": rows, "printed": False})

    @app.get("/api/samples/etiketki.csv")
    def api_sample_csv():
        require()
        return send_file(io.BytesIO(sample_csv()), mimetype="text/csv", as_attachment=True, download_name="etiketki-obrazec.csv")

    @app.get("/api/samples/etiketki.xlsx")
    def api_sample_xlsx():
        require()
        return send_file(io.BytesIO(sample_xlsx()), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name="etiketki-obrazec.xlsx")

    @app.get("/api/samples/etiketki-<int:count>.<ext>")
    def api_sample_pack(count, ext):
        require()
        if count not in {10, 100, 1000} or ext not in {"csv", "xlsx"}:
            abort(404)
        rows = sample_table(count)
        if ext == "csv":
            payload = sample_csv(rows)
            mime = "text/csv"
        else:
            payload = sample_xlsx(rows)
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return send_file(io.BytesIO(payload), mimetype=mime, as_attachment=True, download_name=f"etiketki-{count}.{ext}")

    @app.post("/api/files/preview")
    def api_file_preview():
        require()
        upload = request.files.get("file")
        if not upload:
            return jsonify({"ok": False, "error": "Нет файла."}), 400
        fmt = get_format(request.form.get("media_id") or roll())
        if not fmt:
            return jsonify({"ok": False, "error": "Неизвестный размер."}), 400
        rotate = int(request.form.get("rotate") or 0) % 360
        fit = request.form.get("fit") or "contain"
        token = uuid.uuid4().hex
        folder = data / "previews"
        folder.mkdir(parents=True, exist_ok=True)
        source = folder / f"{token}-src{Path(upload.filename or '').suffix.lower()}"
        upload.save(source)
        page = max(1, int(request.form.get("page") or 1))
        image = _load_upload(source, page)
        if image is None:
            return jsonify({"ok": False, "error": "Файл не открылся. PDF требует pdftoppm на этом компьютере."}), 422
        plate, warnings = _fit_image(image, fmt, rotate, fit)
        plate.save(folder / f"{token}.png")
        (folder / f"{token}.json").write_text(json.dumps({"media_id": fmt["id"], "page": page, "rotate": rotate, "fit": fit, "name": upload.filename}))
        raw = io.BytesIO()
        plate.convert("L").save(raw, format="PNG")
        return jsonify({"ok": True, "token": token, "png": base64.b64encode(raw.getvalue()).decode(), "warnings": warnings, "printed": False})

    @app.post("/api/files/prepare")
    def api_file_prepare():
        require()
        body = guard_json()
        if not body.get("confirm"):
            return jsonify({"ok": False, "error": "Подтвердите подготовку файла. Сам по себе предпросмотр ничего не печатает."}), 400
        token = str(body.get("token") or "")
        if not token.isalnum():
            abort(400)
        meta_path = data / "previews" / f"{token}.json"
        png = data / "previews" / f"{token}.png"
        if not meta_path.is_file() or not png.is_file():
            abort(404)
        meta = json.loads(meta_path.read_text())
        fmt = get_format(meta["media_id"])
        img = Image.open(png).convert("1")
        doc = {"name": meta.get("name") or "Файл", "media_id": fmt["id"], "width_mm": fmt["width_mm"], "height_mm": fmt["height_mm"], "format": "layout-1", "objects": [], "variables": []}
        result = spool_image(img, doc, int(body.get("copies") or 1), "", user())
        return jsonify(result), result.get("status", 200)

    @app.get("/api/assets")
    def api_assets():
        require()
        with db() as conn:
            rows = [dict(row) for row in conn.execute("SELECT id, name, mime, created_by, created_at FROM assets ORDER BY created_at DESC")]
        return jsonify({"assets": rows})

    @app.post("/api/assets")
    def api_asset_upload():
        require()
        upload = request.files.get("file")
        if not upload:
            return jsonify({"ok": False, "error": "Нет файла."}), 400
        asset_id = uuid.uuid4().hex[:16]
        suffix = Path(upload.filename or "").suffix.lower()
        folder = data / "assets"
        folder.mkdir(parents=True, exist_ok=True)
        original = folder / f"{asset_id}{suffix}"
        upload.save(original)
        if suffix == ".svg":
            if not _svg_safe(original.read_text(errors="ignore")):
                original.unlink()
                return jsonify({"ok": False, "error": "SVG отклонён: в нём есть скрипт или внешняя ссылка."}), 400
            png = folder / f"{asset_id}.png"
            if not _raster_svg(original, png):
                original.unlink()
                return jsonify({"ok": False, "error": "SVG не удалось безопасно превратить в изображение."}), 400
        elif suffix == ".pdf":
            png = folder / f"{asset_id}.png"
            if not _pdf_page(original, png):
                original.unlink()
                return jsonify({"ok": False, "error": "PDF не удалось открыть."}), 400
            original.unlink()
        elif suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
            original.unlink()
            return jsonify({"ok": False, "error": "Нужен PNG, JPG, WebP, PDF или проверенный SVG."}), 400
        else:
            Image.open(original).verify()
        with db() as conn:
            conn.execute("INSERT INTO assets (id, name, mime, filename, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?)", (asset_id, upload.filename, upload.mimetype, original.name, user(), now()))
            conn.commit()
        return jsonify({"ok": True, "id": asset_id})

    @app.get("/api/assets/<asset_id>")
    def api_asset_file(asset_id):
        require()
        path = asset_file(asset_id)
        if not path:
            abort(404)
        return send_file(path)

    @app.post("/api/fonts")
    def api_font_upload():
        require()
        upload = request.files.get("file")
        if not upload or Path(upload.filename or "").suffix.lower() not in {".ttf", ".otf"}:
            return jsonify({"ok": False, "error": "Нужен файл TTF или OTF."}), 400
        folder = data / "user-fonts"
        folder.mkdir(parents=True, exist_ok=True)
        name = Path(upload.filename).name.replace("/", "")
        upload.save(folder / name)
        return jsonify({"ok": True, "family": "user:" + name})

    @app.get("/api/fonts")
    def api_fonts():
        require()
        families = list(__import__("studio.model", fromlist=["TEXT_FONTS"]).TEXT_FONTS)
        extra = [path.name for path in (data / "user-fonts").glob("*")] if (data / "user-fonts").is_dir() else []
        return jsonify({"families": families, "uploaded": extra})

    @app.post("/api/assistant")
    def api_assistant():
        require()
        body = guard_json()
        prompt = str(body.get("prompt") or "")[:2000]
        current = body.get("document") if isinstance(body.get("document"), dict) else None
        model = propose(prompt, current, roll())
        gap = raster_gap(prompt, model.get("document") or {}) if model.get("source") == "model" else ""
        if gap:
            rules = apply_rules(prompt, current, roll(), called=True)
            rules["model_error"] = gap
            rules["note"] = rules["note"] + " Причина: " + gap + "."
            rules["print_executed"] = False
            return jsonify(rules)
        model["print_executed"] = False
        return jsonify(model)

    @app.get("/api/assistant/status")
    def api_assistant_status():
        require()
        return jsonify(probe())

    @app.post("/api/image-preview")
    def api_image_preview():
        require()
        body = guard_json()
        obj = body.get("object") if isinstance(body.get("object"), dict) else {}
        path = asset_file(str(obj.get("asset_id") or ""))
        if not path:
            return jsonify({"ok": False, "error": "Нет изображения."}), 404
        box = (max(8, int(round(float(obj.get("w_mm") or 20) * 8))), max(8, int(round(float(obj.get("h_mm") or 20) * 8))))
        plate = prepare_asset(path, obj, box)
        raw = io.BytesIO()
        plate.save(raw, format="PNG")
        return jsonify({"ok": True, "png": base64.b64encode(raw.getvalue()).decode(), "printed": False})

    @app.get("/api/jobs")
    def api_jobs():
        require()
        with db() as conn:
            rows = [dict(row) for row in conn.execute("SELECT id, created_at, user, template_name, media_id, copies, status, error FROM jobs ORDER BY created_at DESC LIMIT 300")]
        return jsonify({"jobs": rows, "zone": "Europe/Moscow"})

    @app.get("/api/jobs/<job_id>/thumb")
    def api_job_thumb(job_id):
        require()
        path = data / "spool" / f"{job_id}.png"
        if not path.is_file() or not job_id.isalnum():
            abort(404)
        return send_file(path)

    @app.post("/api/jobs/<job_id>/again")
    def api_job_again(job_id):
        require()
        with db() as conn:
            row = conn.execute("SELECT payload, template_id FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            abort(404)
        doc = json.loads(row["payload"])
        if not doc.get("objects") and (data / "spool" / f"{job_id}.png").is_file():
            img = Image.open(data / "spool" / f"{job_id}.png").convert("1")
        else:
            img, report = render_document(doc, {}, FONTS, asset_file, data / "user-fonts")
            if report["errors"]:
                return jsonify({"ok": False, "warnings": report["warnings"]}), 422
        result = spool_image(img, doc, 1, row["template_id"] or "", user())
        result["replayed_automatically"] = False
        return jsonify(result), result.get("status", 200)

    @app.get("/api/stats")
    def api_stats():
        require()
        with db() as conn:
            jobs = conn.execute("SELECT status, media_id, copies, template_name FROM jobs").fetchall()
        prepared = sum(1 for row in jobs)
        accepted = sum(row["copies"] for row in jobs if row["status"] == "accepted_file")
        confirmed = sum(row["copies"] for row in jobs if str(row["status"]).casefold() == "owner_verified")
        by_media = {}
        by_template = {}
        errors = sum(1 for row in jobs if row["status"] == "error")
        for row in jobs:
            by_media[row["media_id"]] = by_media.get(row["media_id"], 0) + row["copies"]
            by_template[row["template_name"] or "без шаблона"] = by_template.get(row["template_name"] or "без шаблона", 0) + 1
        return jsonify({
            "jobs": prepared,
            "labels_accepted_file": accepted,
            "labels_owner_confirmed": confirmed,
            "errors": errors,
            "by_media": by_media,
            "by_template": by_template,
            "note": "Принятые в файл считаются только в тестовом режиме." if not physical_enabled() else "Передача в очередь не означает, что этикетка вышла.",
            "mode": transport(),
        })

    @app.get("/api/diagnostics")
    def api_diagnostics():
        require()
        profiles = {key: {"speed_ips": profile_for(key)["speed_ips"], "density": profile_for(key)["density"], "shift_x_dots": profile_for(key)["shift_x_dots"], "shift_y_dots": profile_for(key)["shift_y_dots"], "keep_calibrated_gap": profile_for(key)["keep_calibrated_gap"]} for key in ("THERMO-ECO-100x50", "THERMO-ECO-75x120")}
        device = printer_status(roll())
        return jsonify({"transport": transport(), "physical_print": physical_enabled(), "usb": device.get("usb"), "cups": device.get("cups_raw"), "canon": device.get("canon"), "profiles_readonly": profiles, "recorded_roll": roll(), "printer": device})

    return app


def _bootstrap(data: Path) -> None:
    users_path = data / "users.json"
    if not users_path.exists():
        users_path.write_text("{}\n")
        users_path.chmod(0o600)
    if not (data / "roll.json").exists():
        (data / "roll.json").write_text(json.dumps({"media_id": "THERMO-ECO-75x120"}))
    with connect(data) as conn:
        count = conn.execute("SELECT COUNT(*) FROM templates").fetchone()[0]
        have = {(row["name"], row["media_id"]) for row in conn.execute("SELECT name, media_id FROM templates")}
        from studio.layouts import catalog_layouts
        pending = library() if count == 0 else []
        pending.extend(catalog_layouts())
        for doc in pending:
            clean, _errors = validate_document(doc)
            if clean is None or (clean["name"], clean["media_id"]) in have:
                continue
            save_template(conn, clean, "studio")
            have.add((clean["name"], clean["media_id"]))


def _svg_safe(text: str) -> bool:
    sample = text.lower()
    banned = ("<script", "javascript:", "onload", "onclick", "<foreignobject", "<iframe", "entity", "xlink:href=\"http", "href=\"http")
    return not any(token in sample for token in banned)


def _raster_accepted_pdf(blob: bytes, page: int) -> Image.Image | None:
    """Rasterize only the qpdf rewrite. The original bytes never reach pdftoppm."""
    from studio.qpdfgate import decide
    decision = decide(blob)
    if not decision.print_bytes:
        return None
    with tempfile.TemporaryDirectory(prefix="pdfpreview-") as raw:
        root = Path(raw)
        os.chmod(root, 0o700)
        source = root / "print.pdf"
        source.write_bytes(decision.print_bytes)
        os.chmod(source, 0o600)
        stem = root / "page"
        try:
            subprocess.run(
                ["pdftoppm", "-png", "-f", str(page), "-l", str(page), "-r", "144", str(source), str(stem)],
                check=True,
                timeout=30,
                capture_output=True,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        images = sorted(root.glob("page*.png"))
        if not images:
            return None
        return Image.open(images[0]).convert("RGB")


def _pdf_page(source: Path, dest: Path) -> bool:
    image = _raster_accepted_pdf(source.read_bytes(), 1)
    if image is None:
        return False
    image.convert("RGBA").save(dest)
    return dest.is_file()


def _raster_svg(source: Path, dest: Path) -> bool:
    try:
        subprocess.run(["/usr/bin/qlmanage", "-t", "-s", "800", "-o", str(dest.parent), str(source)], check=True, timeout=20, capture_output=True)
        made = dest.parent / (source.name + ".png")
        if made.is_file():
            Image.open(made).convert("RGBA").save(dest)
            made.unlink()
            return True
    except (OSError, subprocess.SubprocessError):
        return False
    return False


def _load_upload(path: Path, page: int) -> Image.Image | None:
    if path.suffix.lower() == ".pdf":
        return _raster_accepted_pdf(path.read_bytes(), page)
    try:
        return Image.open(path).convert("RGB")
    except OSError:
        return None


def _fit_image(image: Image.Image, fmt: dict, rotate: int, fit: str) -> tuple[Image.Image, list[str]]:
    warnings = []
    if rotate in {90, 180, 270}:
        image = image.rotate(-rotate, expand=True)
    dots_w, dots_h = int(fmt["width_mm"] * 8), int(fmt["height_mm"] * 8)
    if image.width < dots_w * 0.7 or image.height < dots_h * 0.7:
        warnings.append("Разрешения файла мало для этой этикетки. Мелкий текст может расплыться.")
    if fit == "actual":
        scale = 1
    elif fit == "cover":
        scale = max(dots_w / image.width, dots_h / image.height)
    else:
        scale = min(dots_w / image.width, dots_h / image.height)
    resized = image.resize((max(1, int(round(image.width * scale))), max(1, int(round(image.height * scale)))), Image.Resampling.NEAREST if scale >= 1 else Image.Resampling.BOX)
    plate = Image.new("L", (dots_w, dots_h), 255)
    x = (dots_w - resized.width) // 2
    y = (dots_h - resized.height) // 2
    if resized.width > dots_w or resized.height > dots_h:
        warnings.append("Края файла не входят в этикетку и будут обрезаны.")
        left = max(0, (resized.width - dots_w) // 2)
        top = max(0, (resized.height - dots_h) // 2)
        resized = resized.crop((left, top, left + dots_w, top + dots_h))
        x = y = 0
    plate.paste(resized.convert("L"), (x, y))
    mono = plate.point(lambda p: 0 if p < 160 else 255).convert("1")
    return mono, warnings


def main() -> None:
    port = int(os.environ.get("STUDIO_PORT", "8088"))
    host = os.environ.get("STUDIO_HOST", "127.0.0.1")
    create_app().run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
