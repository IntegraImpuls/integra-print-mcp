"""File-transport confirmation checks. No physical printer and no /usr/bin/lp."""
import base64
import hashlib
import io
import json
import os
import sqlite3
import sys
import threading
from http.client import HTTPConnection
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.mcpapi import record_owner_verified
from studio.printflow import submit_raw
from integra_print_mcp.server import Handler
from http.server import ThreadingHTTPServer


def fail(message):
    raise SystemExit(message)


def post(port, payload, token, accept="application/json", session="", host=None):
    body = json.dumps(payload).encode()
    headers = {
        "Content-Type": "application/json",
        "Accept": accept,
        "Authorization": "Bearer " + token,
        "Content-Length": str(len(body)),
    }
    if session:
        headers["Mcp-Session-Id"] = session
    if host:
        headers["Host"] = host
    conn = HTTPConnection("127.0.0.1", port, timeout=20)
    conn.request("POST", "/mcp", body=body, headers=headers)
    response = conn.getresponse()
    ctype = response.getheader("Content-Type") or ""
    sid = response.getheader("Mcp-Session-Id") or ""
    if "text/event-stream" in ctype:
        return response.status, ctype, sid, response
    raw = response.read()
    response.close()
    parsed = json.loads(raw.decode()) if raw else {}
    return response.status, ctype, sid, parsed


def call(port, token, name, arguments, session=""):
    status, _ctype, _sid, body = post(port, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }, token, session=session)
    if status != 200:
        fail(f"{name} HTTP {status}")
    result = body["result"]
    return result, result.get("structuredContent") or {}


def code_of(data, token):
    conn = sqlite3.connect(data / "studio.db")
    row = conn.execute("SELECT confirm_code FROM print_tokens WHERE token=?", (token,)).fetchone()
    conn.close()
    return row[0]


def read_sse(response):
    chunks = []
    while True:
        line = response.fp.readline()
        if not line:
            return None
        if line in {b"\n", b"\r\n"}:
            break
        if line.startswith(b"data:"):
            chunks.append(line[5:].strip())
    return json.loads(b"\n".join(chunks).decode())


def main():
    folder = Path("/tmp/integra-print-filecheck")
    if folder.exists():
        import shutil
        shutil.rmtree(folder)
    folder.mkdir()
    data = folder / "data"
    data.mkdir()
    secret = "filecheck-file-token"
    other = "filecheck-other-token"
    scopes = [
        "printers.read", "templates.read", "templates.write", "labels.prepare",
        "documents.search", "documents.preview", "print.prepare", "print.execute", "print.cancel",
    ]
    auth = {"clients": [
        {"id": "filecheck", "sha256": hashlib.sha256(secret.encode()).hexdigest(), "scopes": scopes},
        {"id": "intruder", "sha256": hashlib.sha256(other.encode()).hexdigest(), "scopes": scopes},
    ]}
    (folder / "auth.json").write_text(json.dumps(auth))
    os.environ["STUDIO_DATA"] = str(data)
    os.environ["STUDIO_TRANSPORT"] = "file"
    os.environ["STUDIO_LP"] = "/usr/bin/lp"
    os.environ.pop("STUDIO_LP_IS_TEST", None)
    os.environ.pop("STUDIO_ENGINE", None)
    os.environ["PRINT_MCP_AUTH"] = str(folder / "auth.json")
    os.environ["PRINT_PUBLIC_BASE"] = "http://127.0.0.1:8088"
    os.environ["USB_NODE"] = "/tmp/integra-print-no-such-usb"
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        _status, _ctype, session, hello = post(port, {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {"elicitation": {}}, "clientInfo": {"name": "filecheck", "version": "0"}},
        }, secret)
        assert hello["result"]["serverInfo"]["version"] == "1.5.0"
        assert "owner_verified" in hello["result"]["instructions"]
        assert "print_physical_confirm" in hello["result"]["instructions"]
        assert session
        _status, tools = post(port, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, secret)[0], None
        status, _c, _s, tools = post(port, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, secret)
        names = {item["name"] for item in tools["result"]["tools"]}
        assert "label_layout" in names and "print_execute" in names and "media_set" in names
        assert len(names) == 39

        # 1-3. Natural-language layout, real PNG, two centered lines.
        made, label = call(port, secret, "label_layout", {
            "media": "75x120",
            "name": "Счёт",
            "lines": [
                {"text": "Счёт №67 Н1Т", "bold": True, "role": "primary"},
                {"text": "Вторая строка", "role": "secondary"},
            ],
        })
        objects = label["document"]["objects"]
        assert len(objects) == 2
        assert all(obj["align"] == "center" and obj["valign"] == "middle" and obj["autofit"] for obj in objects)
        assert objects[0]["bold"] is True and objects[1]["bold"] is False
        assert objects[0]["y_mm"] + objects[0]["h_mm"] <= objects[1]["y_mm"] + 0.05
        width = label["document"]["width_mm"]
        for obj in objects:
            assert abs((obj["x_mm"] + obj["w_mm"] / 2) - width / 2) < 0.2
        preview, seen = call(port, secret, "label_preview", {"draft_id": label["draft_id"], "revision": 1})
        image = next(item for item in preview["content"] if item["type"] == "image")
        raw = base64.b64decode(image["data"])
        assert raw.startswith(b"\x89PNG") and Image.open(io.BytesIO(raw)).size == (600, 960)
        assert seen["width_mm"] == 75

        # Unknown parameter is an error, not a silent drop.
        bad, bad_body = call(port, secret, "label_update", {
            "draft_id": label["draft_id"], "revision": 1,
            "operations": [{"op": "move", "type": "text", "x_mm": 10, "dx_mm": 1}],
        })
        assert bad["isError"] is True and "x_mm" in bad_body["error"]

        moved, moved_body = call(port, secret, "label_update", {
            "draft_id": label["draft_id"], "revision": 1,
            "operations": [{"op": "move", "object_id": objects[0]["id"], "x_mm": 6, "y_mm": objects[0]["y_mm"]}],
        })
        assert moved["isError"] is False
        shifted = next(obj for obj in moved_body["document"]["objects"] if obj["id"] == objects[0]["id"])
        assert shifted["x_mm"] == 6
        back, _back = call(port, secret, "label_update", {
            "draft_id": label["draft_id"], "revision": 2,
            "operations": [{"op": "center", "object_ids": [obj["id"] for obj in objects], "axis": "both"}],
        })
        assert back["isError"] is False

        # 4. Three identical copies stay unsent.
        prepared, job = call(port, secret, "print_prepare", {
            "draft_id": label["draft_id"], "revision": 3, "copies": 3, "idempotency_key": "three",
        })
        assert job["status"] == "AWAITING_CONFIRMATION" and job["copies"] == 3 and len(job["jobs"]) == 3
        assert job["consent"]["text_reply_is_consent"] is False
        assert job["payload_hash"]

        # 16 first: no human consent, including a model flag.
        denied, denied_body = call(port, secret, "print_execute", {"print_token": job["print_token"], "confirmed": True})
        assert denied["isError"] is True and denied_body["sent"] is False
        try:
            submit_raw(data / "spool" / "none.tspl", "nope")
            fail("file transport called lp")
        except RuntimeError:
            pass

        # 5-6. In-client elicitation, then file execution.
        status, ctype, sid, stream = post(port, {
            "jsonrpc": "2.0", "id": 7, "method": "tools/call",
            "params": {"name": "print_execute", "arguments": {"print_token": job["print_token"], "idempotency_key": "send-three"}},
        }, secret, accept="application/json, text/event-stream", session=session)
        assert status == 200 and "text/event-stream" in ctype
        card = read_sse(stream)
        assert card["method"] == "elicitation/create"
        elicit_id = card["id"]
        # 12. A foreign client cannot accept the card.
        foreign_status, _fc, _fs, foreign_body = post(port, {
            "jsonrpc": "2.0", "id": elicit_id,
            "result": {"action": "accept", "content": {"approve": True}},
        }, other)
        assert foreign_status == 403
        ok_status, _oc, _os, ok_body = post(port, {
            "jsonrpc": "2.0", "id": elicit_id,
            "result": {"action": "accept", "content": {"approve": True}},
        }, secret)
        assert ok_status == 202
        finished = read_sse(stream)
        stream.close()
        sent = finished["result"]["structuredContent"]
        assert sent["status"] == "accepted_file" and sent["sent"] is False
        assert len(sent["jobs"]) == 3

        # 7. A second confirmation does not write another execution.
        repeat, repeat_body = call(port, secret, "print_execute", {
            "print_token": job["print_token"], "idempotency_key": "send-three",
        })
        assert repeat_body.get("duplicate") is True
        again, again_body = call(port, secret, "print_execute", {
            "print_token": job["print_token"], "idempotency_key": "send-three-again",
        })
        assert again["isError"] is True and again_body["sent"] is False

        # 14-15. The stored result survives a new connection.
        replay, replay_body = call(port, secret, "print_execute", {
            "print_token": job["print_token"], "idempotency_key": "send-three",
        })
        assert replay_body.get("duplicate") is True and replay_body["status"] == "accepted_file"

        # 8. A layout change voids an earlier approval.
        second, second_body = call(port, secret, "label_layout", {
            "media": "75x120",
            "lines": [{"text": "Один", "role": "primary"}, {"text": "Два", "role": "secondary"}],
        })
        prepared_b, job_b = call(port, secret, "print_prepare", {
            "draft_id": second_body["draft_id"], "revision": 1, "copies": 1,
        })
        from studio.mcpapi import approve_any
        assert approve_any(data, job_b["print_token"], code_of(data, job_b["print_token"])) is None
        changed, changed_body = call(port, secret, "label_update", {
            "draft_id": second_body["draft_id"], "revision": 1,
            "operations": [{"op": "style", "object_id": changed_id(second_body), "text": "Изменено"}],
        })
        assert changed_body["revision"] == 2
        voided, voided_body = call(port, secret, "print_execute", {"print_token": job_b["print_token"]})
        assert voided["isError"] is True and voided_body["sent"] is False

        # 9. Expiry.
        prepared_c, job_c = call(port, secret, "print_prepare", {
            "draft_id": second_body["draft_id"], "revision": 2, "copies": 1,
        })
        conn = sqlite3.connect(data / "studio.db")
        conn.execute("UPDATE print_tokens SET expires_at=? WHERE token=?", ("2000-01-01 00:00:00", job_c["print_token"]))
        conn.commit()
        conn.close()
        expired, expired_body = call(port, secret, "print_execute", {"print_token": job_c["print_token"]})
        assert expired["isError"] is True and "истёк" in expired_body["error"]

        # 10. Cancel.
        prepared_d, job_d = call(port, secret, "print_prepare", {
            "draft_id": second_body["draft_id"], "revision": 2, "copies": 1,
        })
        cancelled, cancelled_body = call(port, secret, "print_cancel", {"job_id": job_d["jobs"][0]["id"]})
        assert cancelled_body["status"] == "CANCELLED"
        dead, dead_body = call(port, secret, "print_execute", {"print_token": job_d["print_token"]})
        assert dead["isError"] is True and dead_body["sent"] is False

        # 11. Two prepared jobs stay independent.
        left, left_body = call(port, secret, "label_layout", {
            "media": "75x120", "lines": [{"text": "Левая", "role": "body"}],
        })
        right, right_body = call(port, secret, "label_layout", {
            "media": "75x120", "lines": [{"text": "Правая", "role": "body"}],
        })
        one, one_body = call(port, secret, "print_prepare", {"draft_id": left_body["draft_id"], "revision": 1, "copies": 1})
        two, two_body = call(port, secret, "print_prepare", {"draft_id": right_body["draft_id"], "revision": 1, "copies": 1})
        assert approve_any(data, one_body["print_token"], code_of(data, one_body["print_token"])) is None
        only, only_body = call(port, secret, "print_execute", {"print_token": one_body["print_token"], "idempotency_key": "only-left"})
        assert only_body["status"] == "accepted_file"
        other_job, other_body = call(port, secret, "print_execute", {"print_token": two_body["print_token"]})
        assert other_job["isError"] is True and other_body["sent"] is False

        # 13. Restart the MCP process between prepare and confirm. The file gate remains.
        hold, hold_body = call(port, secret, "print_prepare", {"draft_id": right_body["draft_id"], "revision": 1, "copies": 1})
        httpd.shutdown()
        httpd.server_close()
        revived = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        revived_port = revived.server_address[1]
        revived_thread = threading.Thread(target=revived.serve_forever, daemon=True)
        revived_thread.start()
        assert approve_any(data, hold_body["print_token"], code_of(data, hold_body["print_token"])) is None
        resumed, resumed_body = call(revived_port, secret, "print_execute", {
            "print_token": hold_body["print_token"], "idempotency_key": "after-restart",
        })
        assert resumed_body["status"] == "accepted_file"
        revived.shutdown()

        # Owner acceptance records paper-out and does not create a print.
        conn = sqlite3.connect(data / "studio.db")
        sample = conn.execute("SELECT id FROM jobs WHERE status='accepted_file' LIMIT 1").fetchone()
        conn.execute("UPDATE jobs SET status='SENT_TO_PRINTER' WHERE id=?", (sample[0],))
        conn.commit()
        conn.close()
        recorded = record_owner_verified(data, [sample[0]], "Все 3 этикетки вышли отлично.", "op-test", "a" * 64)
        assert recorded["ok"] and recorded["reprinted"] is False
        conn = sqlite3.connect(data / "studio.db")
        status_row = conn.execute("SELECT status FROM jobs WHERE id=?", (sample[0],)).fetchone()
        audit = conn.execute("SELECT action FROM audit WHERE action='job.owner_verified'").fetchone()
        conn.close()
        assert status_row[0] == "owner_verified" and audit
        print("ok filecheck file", port)
    finally:
        try:
            httpd.shutdown()
        except Exception:
            pass


def changed_id(body):
    return body["document"]["objects"][0]["id"]


if __name__ == "__main__":
    main()
