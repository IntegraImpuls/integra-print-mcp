import io
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from werkzeug.security import generate_password_hash

from studio.web import create_app


def build(tmp: Path):
    users = {
        "operator": {"role": "user", "name": "Operator", "password_hash": generate_password_hash("test-pass-one")},
        "reviewer": {"role": "user", "name": "Reviewer", "password_hash": generate_password_hash("test-pass-two")},
        "admin": {"role": "admin", "name": "admin", "password_hash": generate_password_hash("test-pass-admin")},
    }
    (tmp / "users.json").write_text(json.dumps(users))
    app = create_app(tmp)
    app.config["TESTING"] = True
    return app.test_client()


def test_equal_rights_and_no_admin(tmp_path):
    client = build(tmp_path)
    page = client.get("/")
    assert page.status_code == 200
    text = page.get_data(as_text=True)
    assert "Выйти" not in text and "Пароль" not in text and "login" not in text.lower()
    assert client.get("/login", follow_redirects=False).status_code == 302
    assert client.post("/login", json={"username": "admin", "password": "test-pass-admin"}).status_code == 404
    assert client.post("/api/password", json={"current": "x", "new": "yyyyyyyy"}).status_code == 404
    home = client.get("/api/home").get_json()
    assert home["user"] is None
    assert home["printer"]["connected"] is False
    assert home["roll"]["id"] == "THERMO-ECO-75x120"
    blocked = client.post("/api/maintenance", json={"action": "calibrate"})
    assert blocked.status_code == 403
    assert client.post("/api/print", json={}).status_code == 403
    roll = client.post("/api/roll", json={"media_id": "THERMO-ECO-100x50"})
    assert roll.status_code == 200 and roll.get_json()["sent_to_printer"] is False


def test_template_roundtrip_and_prepare(tmp_path):
    client = build(tmp_path)
    templates = client.get("/api/templates").get_json()["templates"]
    assert len(templates) >= 30
    cable = next(item for item in templates if item["name"] == "Кабель и оборудование" and item["media_id"] == "THERMO-ECO-75x120")
    full = client.get("/api/templates/" + cable["id"]).get_json()
    doc = full["document"]
    data = {"name": "Кабель HDMI, 2 м", "sku": "HDMI-2M", "barcode": "HDMI-2M"}
    rendered = client.post("/api/render", json={"document": doc, "data": data}).get_json()
    assert rendered["ok"], rendered["warnings"]
    assert rendered["roll_match"] is True
    mismatch = dict(doc)
    mismatch["media_id"] = "THERMO-ECO-100x50"
    mismatch["width_mm"] = 100
    mismatch["height_mm"] = 50
    denied = client.post("/api/prepare", json={"document": mismatch, "data": data, "copies": 1})
    assert denied.status_code == 409
    prepared = client.post("/api/prepare", json={"document": doc, "data": data, "copies": 2, "template_id": cable["id"]})
    assert prepared.status_code == 200, prepared.get_json()
    jobs = prepared.get_json()["jobs"]
    assert len(jobs) == 2
    assert all(job["physical"] is False for job in jobs)
    once = client.post("/api/prepare", json={"document": doc, "data": data, "copies": 1, "template_id": cable["id"], "client_key": "phase15-same-key"})
    again = client.post("/api/prepare", json={"document": doc, "data": data, "copies": 1, "template_id": cable["id"], "client_key": "phase15-same-key"})
    assert once.status_code == 200 and again.status_code == 200
    assert again.get_json()["duplicate"] is True
    assert again.get_json()["jobs"][0]["id"] == once.get_json()["jobs"][0]["id"]
    spool = tmp_path / "spool" / f"{jobs[0]['id']}.tspl"
    blob = spool.read_bytes()
    assert b"PRINT 1,1" in blob and b"GAP " not in blob.split(b"BITMAP")[0]
    saved = client.put("/api/templates/" + cable["id"], json={"document": doc, "revision": full["revision"]}).get_json()
    conflict = client.put("/api/templates/" + cable["id"], json={"document": doc, "revision": full["revision"]})
    assert conflict.status_code == 409
    versions = client.get(f"/api/templates/{cable['id']}/versions").get_json()["versions"]
    assert len(versions) >= 2
    restored = client.post(f"/api/templates/{cable['id']}/versions/{versions[-1]['id']}/restore")
    assert restored.status_code == 200


def test_csv_leading_zeros_and_assistant_offline(tmp_path):
    client = build(tmp_path)
    table = client.post("/api/batch/inspect", data={"file": (io.BytesIO("Артикул,Название\n001234,Кабель\n".encode()), "rows.csv")}).get_json()
    assert table["rows"][0][0] == "001234"
    assistant = client.post("/api/assistant", json={"prompt": "Создай этикетку 100×50 для кабеля HDMI длиной 2 метра, артикул HDMI-2M. Название сверху, штрихкод снизу."}).get_json()
    assert assistant["print_executed"] is False
    assert assistant["source"] == "rules"
    assert any(obj["type"] == "barcode" for obj in assistant["document"]["objects"])
    seq = client.post("/api/sequence", json={"prefix": "SN-", "start": 7, "step": 1, "count": 3}).get_json()
    assert [row["serial_number"] for row in seq["rows"]] == ["SN-7", "SN-8", "SN-9"]


def test_network_and_origin(tmp_path):
    client = build(tmp_path)
    assert client.get("/health").status_code == 200
    assert client.get("/health", environ_base={"REMOTE_ADDR": "203.0.113.10"}).status_code == 403
    assert client.get("/health", environ_base={"REMOTE_ADDR": "198.51.100.20"}).status_code == 403
    assert client.get("/health", environ_base={"REMOTE_ADDR": "192.0.2.10"}).status_code == 403
    spoof = client.get("/health", headers={"X-Forwarded-For": "127.0.0.1"}, environ_base={"REMOTE_ADDR": "203.0.113.10"})
    assert spoof.status_code == 403
    local = client.get("/health", headers={"Host": "127.0.0.1:8088"}, environ_base={"REMOTE_ADDR": "127.0.0.1"})
    assert local.status_code == 200 and local.get_json()["physical_print"] is False
    os.environ["INTEGRA_PRINT_ALLOW"] = "192.0.2.0/24"
    try:
        allowed = client.get("/health", headers={"Host": "192.0.2.10:8088"}, environ_base={"REMOTE_ADDR": "192.0.2.10"})
        assert allowed.status_code == 200
        still_out = client.get("/health", environ_base={"REMOTE_ADDR": "198.51.100.20"})
        assert still_out.status_code == 403
    finally:
        os.environ.pop("INTEGRA_PRINT_ALLOW", None)
    rebind = client.get("/", headers={"Host": "evil.example"}, environ_base={"REMOTE_ADDR": "127.0.0.1"})
    assert rebind.status_code == 403
    cross = client.post("/api/print", json={}, headers={"Origin": "http://evil.example"})
    assert cross.status_code == 403 and not cross.is_json
    fetch_site = client.post("/api/maintenance", json={"action": "calibrate"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert fetch_site.status_code == 403 and not fetch_site.is_json
    blocked = client.post("/api/print", json={})
    assert blocked.status_code == 403 and blocked.is_json
    assert blocked.get_json()["sent"] is False
    users = json.loads((tmp_path / "users.json").read_text())
    assert "password_hash" in users["operator"]


def test_empty_layout_and_roll_copy(tmp_path):
    client = build(tmp_path)
    blank = {
        "format": "layout-1",
        "name": "Пустая",
        "media_id": "THERMO-ECO-75x120",
        "width_mm": 75,
        "height_mm": 120,
        "objects": [],
    }
    rendered = client.post("/api/render", json={"document": blank}).get_json()
    assert rendered["layout_ok"] is True
    assert rendered["empty"] is True
    assert rendered["print_ready"] is False
    assert rendered["print_block"] == "empty"
    denied = client.post("/api/prepare", json={"document": blank, "copies": 1})
    assert denied.status_code == 409
    other = dict(blank)
    other["media_id"] = "THERMO-ECO-100x50"
    other["width_mm"] = 100
    other["height_mm"] = 50
    other["objects"] = [{"type": "text", "text": "HDMI", "x_mm": 2, "y_mm": 2, "w_mm": 40, "h_mm": 8}]
    mismatch = client.post("/api/render", json={"document": other}).get_json()
    assert mismatch["layout_ok"] is True
    assert mismatch["roll_match"] is False
    assert mismatch["print_ready"] is False
    assert mismatch["roll_title"]
    assert mismatch["media_title"]
    assert mismatch["edit_allowed"] is True


def test_print_token_once(tmp_path):
    import os
    script = tmp_path / "lp"
    log = tmp_path / "lp.log"
    script.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" >> \"$LP_LOG\"\nexit 0\n")
    script.chmod(0o755)
    os.environ["STUDIO_TRANSPORT"] = "cups"
    os.environ["STUDIO_LP"] = str(script)
    os.environ["STUDIO_LP_IS_TEST"] = "1"
    os.environ["LP_LOG"] = str(log)
    os.environ.pop("STUDIO_ENGINE", None)
    try:
        client = build(tmp_path)
        cable = next(item for item in client.get("/api/templates").get_json()["templates"] if item["name"] == "Кабель и оборудование" and item["media_id"] == "THERMO-ECO-75x120")
        full = client.get("/api/templates/" + cable["id"]).get_json()
        prepared = client.post("/api/prepare", json={"document": full["document"], "copies": 1, "template_id": cable["id"]})
        assert prepared.status_code == 200, prepared.get_json()
        body = prepared.get_json()
        assert body["print_token"]
        assert log.exists() is False or log.read_text() == ""
        missing = client.post("/api/print", json={"confirmed": True})
        assert missing.status_code == 403 and missing.get_json()["sent"] is False
        printed = client.post("/api/print", json={"token": body["print_token"], "phrase": "ПЕЧАТАТЬ"})
        assert printed.status_code == 200, printed.get_json()
        assert printed.get_json()["physical_confirmation"] is False
        assert "TSC-TE200-RAW" in log.read_text() and "-o" in log.read_text()
        again = client.post("/api/print", json={"token": body["print_token"], "phrase": "ПЕЧАТАТЬ"})
        assert again.status_code == 403
        assert log.read_text().count("TSC-TE200-RAW") == 1
    finally:
        os.environ.pop("STUDIO_TRANSPORT", None)
        os.environ.pop("STUDIO_LP", None)
        os.environ.pop("STUDIO_LP_IS_TEST", None)
        os.environ.pop("LP_LOG", None)


def test_mcp_page_required_before_print(tmp_path):
    import os
    script = tmp_path / "lp"
    log = tmp_path / "lp.log"
    script.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" >> \"$LP_LOG\"\nexit 0\n")
    script.chmod(0o755)
    os.environ["STUDIO_TRANSPORT"] = "cups"
    os.environ["STUDIO_LP"] = str(script)
    os.environ["STUDIO_LP_IS_TEST"] = "1"
    os.environ["STUDIO_MCP_SECRET"] = "test-mcp-secret"
    os.environ["LP_LOG"] = str(log)
    os.environ.pop("STUDIO_ENGINE", None)
    try:
        client = build(tmp_path)
        cable = next(item for item in client.get("/api/templates").get_json()["templates"] if item["name"] == "Кабель и оборудование" and item["media_id"] == "THERMO-ECO-75x120")
        full = client.get("/api/templates/" + cable["id"]).get_json()
        prepared = client.post(
            "/api/prepare",
            json={"document": full["document"], "copies": 1, "template_id": cable["id"], "draft_id": "draft1", "revision": 2},
            headers={"X-Studio-Mcp": "test-mcp-secret"},
        )
        assert prepared.status_code == 200, prepared.get_json()
        token = prepared.get_json()["print_token"]
        assert prepared.get_json()["status_name"] == "AWAITING_CONFIRMATION"
        denied = client.post("/api/print", json={"token": token, "phrase": "ПЕЧАТАТЬ", "confirmed": True})
        assert denied.status_code == 403
        assert "страница по VPN" in denied.get_json()["error"]
        assert not log.exists() or log.read_text() == ""
        page = client.get("/print/confirm/" + token)
        html = page.get_data(as_text=True)
        code = html.split('id="job-code"', 1)[1].split(">", 1)[1].split("<", 1)[0]
        assert code and code != "ПЕЧАТАТЬ"
        assert "Скопировать код" in html
        assert "Задание подтверждено." not in html
        bare = build(tmp_path).post("/print/confirm/" + token, data={"phrase": code}, headers={"X-Studio-Mcp": "test-mcp-secret"})
        assert "не подтверждает" in bare.get_data(as_text=True)
        form = client.post("/print/confirm/" + token, data={"phrase": "ПЕЧАТАТЬ"})
        assert "не совпал" in form.get_data(as_text=True)
        agreed = client.post("/print/confirm/" + token, data={"phrase": code})
        text = agreed.get_data(as_text=True)
        assert "Задание подтверждено." in text
        assert "Вернитесь в чат для отправки на печать" in text
        assert "Скопировать код" not in text
        assert not log.exists() or log.read_text() == ""
        printed = client.post("/api/print", json={"token": token, "phrase": "ПЕЧАТАТЬ"})
        assert printed.status_code == 200, printed.get_json()
        assert log.read_text().count("TSC-TE200-RAW") == 1
        again = client.post("/api/print", json={"token": token, "phrase": "ПЕЧАТАТЬ"})
        assert again.status_code == 403
        assert log.read_text().count("TSC-TE200-RAW") == 1
    finally:
        os.environ.pop("STUDIO_TRANSPORT", None)
        os.environ.pop("STUDIO_LP", None)
        os.environ.pop("STUDIO_LP_IS_TEST", None)
        os.environ.pop("STUDIO_MCP_SECRET", None)
        os.environ.pop("LP_LOG", None)


if __name__ == "__main__":
    import tempfile
    from pathlib import Path
    for fn in (test_equal_rights_and_no_admin, test_template_roundtrip_and_prepare, test_csv_leading_zeros_and_assistant_offline, test_network_and_origin, test_empty_layout_and_roll_copy, test_print_token_once, test_mcp_page_required_before_print):
        folder = Path(tempfile.mkdtemp())
        fn(folder)
        print("ok", fn.__name__)
