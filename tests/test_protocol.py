"""Protocol checks for Integra Print MCP. No physical printer is called."""
import base64
import hashlib
import io
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.mcpapi import approve_any
from studio.web import ip_allowed
from integra_print_mcp.server import Handler, mcp_peer_allowed
from http.server import ThreadingHTTPServer


def post(url, payload, token, host=None):
    data = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json", "Authorization": "Bearer " + token}
    if host:
        headers["Host"] = host
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode()
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = {"raw": body}
        return exc.code, parsed


def call(url, token, name, arguments, msg_id=1):
    status, body = post(url, {"jsonrpc": "2.0", "id": msg_id, "method": "tools/call", "params": {"name": name, "arguments": arguments}}, token)
    assert status == 200, body
    result = body["result"]
    structured = result.get("structuredContent") or {}
    return result, structured


def confirm_code(data, token):
    import sqlite3
    conn = sqlite3.connect(data / "studio.db")
    row = conn.execute("SELECT confirm_code FROM print_tokens WHERE token=?", (token,)).fetchone()
    conn.close()
    return row[0] if row else ""


def main():
    assert ip_allowed("203.0.113.10") is False
    assert mcp_peer_allowed("198.51.100.8") is False
    assert mcp_peer_allowed("192.0.2.6") is False
    assert mcp_peer_allowed("127.0.0.1") is True
    assert ip_allowed("192.0.2.20") is False
    assert ip_allowed("127.0.0.1") is True
    os.environ["INTEGRA_PRINT_ALLOW"] = "192.0.2.0/24"
    assert ip_allowed("192.0.2.10") is True
    assert mcp_peer_allowed("192.0.2.10") is True
    os.environ.pop("INTEGRA_PRINT_ALLOW", None)
    assert ip_allowed("192.0.2.10") is False
    folder = Path("/tmp/integra-print-mcp-test")
    if folder.exists():
        import shutil
        shutil.rmtree(folder)
    folder.mkdir()
    data = folder / "data"
    data.mkdir()
    page = Image.new("L", (40, 40), "white")
    page_path = folder / "upd.png"
    page.save(page_path)
    catalog = [
        {"id": "doc-upd-15", "title": "УПД 15", "kind": "УПД", "number": "15", "date": "2026-12-15", "counterparty": "Поставщик Пример", "pages": 2, "synthetic": True, "text": "синтетический упд", "preview": "upd.png"},
        {"id": "doc-upd-16", "title": "УПД 16", "kind": "УПД", "number": "16", "date": "2026-12-16", "counterparty": "Другой", "pages": 1, "synthetic": True, "text": "второй", "preview": "upd.png"},
        {"id": "doc-act-15", "title": "Акт 15 декабря", "kind": "акт", "number": "3", "date": "2026-12-15", "counterparty": "Поставщик Пример", "pages": 1, "synthetic": True, "preview": "upd.png"},
    ]
    (folder / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False))
    secret = "protocol-test-token"
    scopes = [
        "printers.read", "templates.read", "templates.write", "labels.prepare",
        "documents.search", "documents.preview", "print.prepare", "print.execute", "print.cancel",
    ]
    auth = {"clients": [
        {"id": "protocol", "sha256": hashlib.sha256(secret.encode()).hexdigest(), "scopes": scopes},
        {"id": "reader", "sha256": hashlib.sha256(b"reader-token").hexdigest(), "scopes": ["printers.read"]},
    ]}
    (folder / "auth.json").write_text(json.dumps(auth))
    script = folder / "lp"
    log = folder / "lp.log"
    script.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" >> \"$LP_LOG\"\nexit 0\n")
    script.chmod(0o755)
    os.environ["STUDIO_DATA"] = str(data)
    os.environ["STUDIO_TRANSPORT"] = "cups"
    os.environ["STUDIO_LP"] = str(script)
    os.environ["STUDIO_LP_IS_TEST"] = "1"
    os.environ["LP_LOG"] = str(log)
    os.environ["PRINT_MCP_AUTH"] = str(folder / "auth.json")
    os.environ["PRINT_MCP_CATALOG"] = str(folder / "catalog.json")
    os.environ["PRINT_PUBLIC_BASE"] = "http://127.0.0.1:8088"
    os.environ.pop("STUDIO_ENGINE", None)
    os.environ.pop("INTEGRA_PRINT_ASSISTANT_URL", None)
    os.environ.pop("INTEGRA_PRINT_ASSISTANT_KEY_FILE", None)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}/mcp"
    try:
        status, denied = post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize"}, "nope", host="evil.example")
        assert status == 403, denied
        status, missing = post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize"}, "nope")
        assert status == 401, missing
        for number in (1, 2):
            status, hello = post(url, {"jsonrpc": "2.0", "id": number, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "protocol-test", "version": "0"}}}, secret)
            assert status == 200 and hello["result"]["serverInfo"]["name"] == "integra-print"
        status, tools = post(url, {"jsonrpc": "2.0", "id": 3, "method": "tools/list"}, secret)
        names = {item["name"] for item in tools["result"]["tools"]}
        assert "label_create" in names and "print_execute" in names and "media_set" in names and len(names) == 39
        assert "document_import" in names and "print_physical_confirm" in names
        listed, body = call(url, secret, "printers_list", {})
        assert body["ok"] and {item["id"] for item in body["printers"]} == {"tsc-te200", "canon-mp495"}
        _result, te = call(url, secret, "printer_status", {"printer": "tsc-te200"})
        assert te["ok"] and te["paper_out_confirmed"] is False
        _result, canon = call(url, secret, "printer_status", {"printer": "canon-mp495"})
        assert canon["color"] == "DEGRADED"
        _result, media = call(url, secret, "media_status", {})
        assert media["installed_media_id"] == "THERMO-ECO-75x120"
        _result, caps = call(url, secret, "printer_capabilities", {"printer": "tsc-te200"})
        shifts = {item["media_id"]: item["shift"] for item in caps["formats"]}
        assert shifts["THERMO-ECO-100x50"] == [-9, 17]
        assert shifts["THERMO-ECO-75x120"] == [0, 0]
        wide, wide_body = call(url, secret, "label_create", {"media": "100x50", "name": "HDMI", "lines": [{"text": "HDMI", "size_pt": 12}]})
        assert wide_body["draft_id"] and wide_body["revision"] == 1
        blocked, blocked_body = call(url, secret, "print_prepare", {"draft_id": wide_body["draft_id"], "revision": 1, "copies": 1})
        assert blocked["isError"] is True and blocked_body["print_block"] == "roll"
        made, label = call(url, secret, "label_create", {"media": "75x120", "name": "HDMI", "lines": [{"text": "Кабель HDMI 3 м", "size_pt": 14, "bold": True, "w_mm": 48, "h_mm": 10}]})
        updated, edited = call(url, secret, "label_update", {"draft_id": label["draft_id"], "revision": 1, "operations": [
            {"op": "add_qr", "value": "https://example.com", "corner": "top_right"},
            {"op": "add_barcode", "value": "HDMI-3M", "symbology": "code128", "x_mm": 4, "y_mm": 40, "w_mm": 50, "h_mm": 16},
            {"op": "style", "type": "text", "bold": True, "size_pt": 14},
            {"op": "move", "type": "barcode", "dy_mm": 3},
        ]})
        assert edited["revision"] == 2
        types = {obj["type"] for obj in edited["document"]["objects"]}
        assert {"text", "qr", "barcode"} <= types
        barcode = next(obj for obj in edited["document"]["objects"] if obj["type"] == "barcode")
        assert barcode["y_mm"] >= 3
        preview, seen = call(url, secret, "label_preview", {"draft_id": label["draft_id"], "revision": 2})
        image = next(item for item in preview["content"] if item["type"] == "image")
        assert image["mimeType"] == "image/png"
        raw = base64.b64decode(image["data"])
        assert raw.startswith(b"\x89PNG")
        opened = Image.open(io.BytesIO(raw))
        assert opened.size == (600, 960)
        assert seen["payload_hash"] if False else seen["width_mm"] == 75
        empty, empty_body = call(url, secret, "label_create", {"media": "75x120", "name": "Пусто"})
        refused, refused_body = call(url, secret, "print_prepare", {"draft_id": empty_body["draft_id"], "revision": 1})
        assert refused["isError"] is True and refused_body["print_block"] == "empty"
        prepared, job = call(url, secret, "print_prepare", {"draft_id": label["draft_id"], "revision": 2, "copies": 2, "idempotency_key": "batch-a"})
        assert job["status"] == "AWAITING_CONFIRMATION" and job["copies"] == 2 and job["print_token"]
        assert not log.exists() or log.read_text() == ""
        early, waiting = call(url, secret, "print_execute", {"print_token": job["print_token"]})
        assert early["isError"] is True and waiting["sent"] is False
        assert not log.exists() or log.read_text() == ""
        stale_phrase = approve_any(data, job["print_token"], "ПЕЧАТАТЬ")
        assert stale_phrase and "не совпал" in stale_phrase
        stale = approve_any(data, job["print_token"], confirm_code(data, job["print_token"]))
        assert stale is None
        changed, newer = call(url, secret, "label_update", {"draft_id": label["draft_id"], "revision": 2, "operations": [{"op": "move", "type": "qr", "dy_mm": 1}]})
        assert newer["revision"] == 3
        voided, voided_body = call(url, secret, "print_execute", {"print_token": job["print_token"]})
        assert voided["isError"] is True and voided_body["sent"] is False
        assert not log.exists() or log.read_text() == ""
        again, second = call(url, secret, "print_prepare", {"draft_id": label["draft_id"], "revision": 3, "copies": 2, "idempotency_key": "batch-b"})
        assert approve_any(data, second["print_token"], "ПЕЧАТАТЬ")
        assert approve_any(data, second["print_token"], confirm_code(data, second["print_token"])) is None
        argued, argued_body = call(url, secret, "print_execute", {"print_token": second["print_token"], "confirmed": True})
        assert argued["isError"] is True and argued_body["sent"] is False
        assert not log.exists() or log.read_text().count("TSC-TE200-RAW") == 0
        done, sent = call(url, secret, "print_execute", {"print_token": second["print_token"], "idempotency_key": "send-b"})
        assert done["isError"] is False and sent["status"] == "SENT_TO_PRINTER" and sent["paper_out_confirmed"] is False
        assert log.read_text().count("TSC-TE200-RAW") == 2
        repeat, repeat_body = call(url, secret, "print_execute", {"print_token": second["print_token"], "idempotency_key": "send-b"})
        assert repeat_body.get("duplicate") is True or repeat["isError"] is True
        assert log.read_text().count("TSC-TE200-RAW") == 2
        found, docs = call(url, secret, "document_search", {"kind": "УПД"})
        assert docs["choose"] is True and docs["count"] == 2
        meta, one = call(url, secret, "document_get_metadata", {"document_id": "doc-act-15"})
        assert one["document"]["date"] == "2026-12-15"
        shot, page_body = call(url, secret, "document_preview", {"document_id": "doc-upd-15", "page": 1})
        assert any(item["type"] == "image" and item["mimeType"] == "image/png" for item in shot["content"])
        missing_page, missing_body = call(url, secret, "document_preview", {"document_id": "doc-upd-15", "page": 9})
        assert missing_page["isError"] is True
        prepared_doc, doc_job = call(url, secret, "document_prepare", {"document_id": "doc-upd-15", "pages": [1], "copies": 2, "color": True})
        assert doc_job["status"] == "AWAITING_CONFIRMATION" and doc_job["warnings"]
        no_doc, no_doc_body = call(url, secret, "print_execute", {"job_id": doc_job["job_id"]})
        assert no_doc["isError"] is True and no_doc_body["sent"] is False
        path_try, path_body = call(url, secret, "document_search", {"query": "УПД", "path": "/etc/passwd"})
        assert path_try["isError"] is True
        status, reader_tools = post(url, {"jsonrpc": "2.0", "id": 9, "method": "tools/list"}, "reader-token")
        reader_names = {item["name"] for item in reader_tools["result"]["tools"]}
        assert "print_execute" not in reader_names and "media_set" not in reader_names and "printers_list" in reader_names
        denied_media, _denied_media_body = call(url, "reader-token", "media_set", {"printer": "tsc-te200", "media": "100x50", "idempotency_key": "reader-no"})
        denied_text = denied_media["content"][0]["text"]
        assert denied_media["isError"] is True and "полномочия" in denied_text
        blocked_call, _blocked_text = call(url, "reader-token", "print_execute", {"print_token": "x"})
        assert blocked_call["isError"] is True
        before = log.read_text().count("TSC-TE200-RAW") if log.exists() else 0
        script.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" >> \"$LP_LOG\"\nexit 1\n")
        failed_label, failed_body = call(url, secret, "label_create", {"media": "75x120", "name": "Сбой", "lines": [{"text": "Сбой связи", "size_pt": 12, "w_mm": 40, "h_mm": 8}]})
        failed_job, failed_prepared = call(url, secret, "print_prepare", {"draft_id": failed_body["draft_id"], "revision": 1, "copies": 1})
        assert approve_any(data, failed_prepared["print_token"], confirm_code(data, failed_prepared["print_token"])) is None
        failed_exec, failed_result = call(url, secret, "print_execute", {"print_token": failed_prepared["print_token"]})
        assert failed_exec["isError"] is True and failed_result["status"] == "FAILED"
        after = log.read_text().count("TSC-TE200-RAW")
        assert after == before + 1
        failed_again, _again_body = call(url, secret, "print_execute", {"print_token": failed_prepared["print_token"]})
        assert failed_again["isError"] is True
        assert log.read_text().count("TSC-TE200-RAW") == after
        print("ok protocol", port)
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
