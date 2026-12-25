"""PDF import of a passive sample page, and human paper-out acceptance."""
import base64
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from studio.mcpapi import dispatch
from studio.store import connect
from studio.web import create_app
from test_enhance01 import _prepare


def test_role_title_is_named(tmp: Path):
    _prepare(tmp)
    made = dispatch("schema-test", "label_create", {
        "media": "100x50",
        "name": "Роль",
        "layout": {"placement": "center", "lines": [{"text": "АЛЬФА", "role": "title"}]},
    })
    assert made["ok"] is False
    assert "primary, secondary" in made["error"] and "body" in made["error"]
    plain = dispatch("schema-test", "label_create", {
        "media": "100x50",
        "name": "Роль",
        "layout": {"placement": "center", "lines": [{"text": "АЛЬФА", "role": "primary"}]},
    })
    assert plain["ok"] and plain["status"] == "DRAFT"


def _sample_pdf() -> bytes:
    image = Image.new("RGB", (248, 350), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(ROOT / "static" / "fonts" / "PTSans-Regular.ttf"), 18)
    draw.text((16, 24), "Sample page", fill="black", font=font)
    draw.text((16, 56), "Образец", fill="black", font=font)
    raw = io.BytesIO()
    image.save(raw, format="PDF", resolution=72.0)
    return raw.getvalue()


def test_sample_pdf_prepares_without_printing(tmp: Path):
    _prepare(tmp)
    blob = _sample_pdf()
    imported = dispatch("doc-test", "document_import", {
        "pdf_base64": base64.b64encode(blob).decode(),
        "mime": "application/pdf",
        "title": "Обезличенный лист",
        "idempotency_key": "anon-import",
    })
    assert imported["ok"], imported.get("error")
    assert imported["sha256"] == __import__("hashlib").sha256(blob).hexdigest()
    assert imported["print_sha256"]
    assert imported["synthetic"] is True and imported["source"] == "client_bytes"
    assert imported["pages"] >= 1
    meta = dispatch("doc-test", "document_get_metadata", {"document_id": imported["document_id"]})
    assert meta["ok"] and meta["document"]["print_sha256"] == imported["print_sha256"]
    assert meta["document"]["sha256"] == imported["sha256"]
    assert meta["document"]["synthetic"] is True and meta["document"]["source"] == "client_bytes"
    preview = dispatch("doc-test", "document_preview", {"document_id": imported["document_id"], "page": 1})
    assert preview["ok"] and preview["png_base64"]
    prepared = dispatch("doc-test", "document_prepare", {
        "document_id": imported["document_id"],
        "pages": [1],
        "copies": 1,
        "printer": "canon-mp495",
        "idempotency_key": "anon-prepare",
    })
    assert prepared["ok"] and prepared["status"] == "AWAITING_CONFIRMATION"
    assert prepared.get("warnings") == []
    with connect(tmp) as conn:
        queued = conn.execute(
            "SELECT COUNT(*) AS n FROM mcp_docjobs WHERE status IN ('SENT_TO_PRINTER', 'EXECUTING', 'owner_verified')"
        ).fetchone()["n"]
    assert queued == 0


def test_render_timeout_is_a_machine_code(tmp: Path, monkeypatch=None):
    if shutil.which("pdftoppm") is None:
        print("skip test_render_timeout_is_a_machine_code: pdftoppm missing")
        return
    _prepare(tmp)
    from studio import enhance
    blob = _sample_pdf()

    def expire(argv, **kwargs):
        if sys.platform.startswith("linux"):
            assert Path(argv[0]).name == "prlimit" and "--cpu=25" in argv and "--as=838860800" in argv
        assert kwargs["timeout"] == 40
        Path(argv[-1] + "-1.png").write_bytes(b"partial")
        raise subprocess.TimeoutExpired(cmd="pdftoppm", timeout=40)

    previous = enhance.subprocess.run
    enhance.subprocess.run = expire
    try:
        blocked = dispatch("doc-test", "document_import", {
            "pdf_base64": base64.b64encode(blob).decode(),
            "mime": "application/pdf",
            "idempotency_key": "anon-timeout",
        })
    finally:
        enhance.subprocess.run = previous
    assert blocked["ok"] is False and blocked["error_code"] == "PDF_RENDER_TIMEOUT"
    assert not list((tmp / "imports" / "blobs").glob("*.pdf"))
    assert not list((tmp / "imports" / "preview").glob("*.png"))


def test_partial_paper_is_not_full_confirmation(_tmp: Path):
    from studio.enhance import _public_batch
    row = {
        "batch_id": "batch",
        "name": "Частично",
        "status": "ACCEPTED_FILE",
        "printer": "tsc-te200",
        "media_id": "THERMO-ECO-100x50",
        "total_copies": 2,
        "content_hash": "ab",
    }
    jobs = [{"status": "owner_verified"}, {"status": "owner_verified"}]
    partial = _public_batch(row, [{}, {}], jobs, {"partial": True, "received": 1, "expected": 2})
    full = _public_batch(row, [{}, {}], jobs, {"partial": False, "received": 2, "expected": 2})
    assert partial["paper_out_confirmed"] is False
    assert full["paper_out_confirmed"] is True


def test_physical_accept_needs_the_page(tmp: Path):
    _prepare(tmp)
    os.environ["PRINT_PUBLIC_BASE"] = "http://127.0.0.1:8088"
    made = dispatch("accept-test", "label_create", {
        "media": "100x50",
        "name": "Приёмка",
        "lines": [{"text": "Приёмка", "size_pt": 14, "w_mm": 40, "h_mm": 8}],
        "idempotency_key": "accept-layout",
    })
    assert made["ok"]
    created = dispatch("accept-test", "print_batch_create", {
        "name": "Одна",
        "media": "100x50",
        "printer": "tsc-te200",
        "items": [{"draft_id": made["draft_id"], "revision": made["revision"], "copies": 1}],
        "idempotency_key": "accept-batch",
    })
    prepared = dispatch("accept-test", "print_batch_prepare", {
        "batch_id": created["batch_id"],
        "idempotency_key": "accept-prepare",
    })
    assert prepared["ok"] and prepared["status"] == "AWAITING_CONFIRMATION"
    app = create_app(tmp)
    app.config["TESTING"] = True
    client = app.test_client()
    page = client.get("/print/confirm/" + prepared["print_token"])
    import re
    code = re.search(r'id="job-code"[^>]*>([^<]+)', page.get_data(as_text=True)).group(1)
    client.post("/print/confirm/" + prepared["print_token"], data={"phrase": code})
    with connect(tmp) as conn:
        before = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
    done = dispatch("accept-test", "print_batch_execute", {
        "print_token": prepared["print_token"],
        "idempotency_key": "accept-run",
    })
    assert done["ok"] and done["paper_out_confirmed"] is False
    denied = dispatch("accept-test", "print_physical_confirm", {
        "batch_id": created["batch_id"],
        "confirmed": True,
        "received_copies": 1,
    })
    assert denied["ok"] is False and denied["reprinted"] is False
    issued = dispatch("accept-test", "print_physical_confirm", {"batch_id": created["batch_id"]})
    assert issued["ok"] and issued["paper_out_confirmed"] is False and issued["accept_url"].endswith(issued["accept_token"])
    token = issued["accept_token"]
    accept = client.get("/print/accept/" + token)
    body = accept.get_data(as_text=True)
    assert accept.status_code == 200 and "ПРИНЯТО" in body and 'value="ПРИНЯТО"' not in body
    mcp = client.post("/print/accept/" + token, data={"phrase": "ПРИНЯТО", "received": "1"}, headers={"X-Studio-Mcp": "1"})
    assert "MCP" in mcp.get_data(as_text=True)
    zero = client.post("/print/accept/" + token, data={"phrase": "ПРИНЯТО", "received": "0"})
    assert "Ноль" in zero.get_data(as_text=True)
    with connect(tmp) as conn:
        status = conn.execute("SELECT status FROM jobs").fetchone()["status"]
    assert status == "accepted_file"
    posted = client.post("/print/accept/" + token, data={"phrase": "ПРИНЯТО", "received": "1", "defect": ""})
    assert "записан" in posted.get_data(as_text=True).casefold()
    again = client.post("/print/accept/" + token, data={"phrase": "ПРИНЯТО", "received": "1"})
    assert "записан" in again.get_data(as_text=True).casefold()
    status = dispatch("accept-test", "print_batch_status", {"batch_id": created["batch_id"]})
    assert status["paper_out_confirmed"] is True
    assert status["status"] == "ACCEPTED_FILE"
    assert status["acceptance"]["received"] == 1 and status["acceptance"]["partial"] is False
    repeat = dispatch("accept-test", "print_physical_confirm", {"batch_id": created["batch_id"]})
    assert repeat["status"] == "owner_verified" and repeat["reprinted"] is False and "accept_url" not in repeat
    with connect(tmp) as conn:
        after = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
        batch = conn.execute("SELECT status FROM print_batches WHERE batch_id=?", (created["batch_id"],)).fetchone()["status"]
    assert after == before and batch == "ACCEPTED_FILE"


def test_other_client_cannot_see_or_cancel(tmp: Path):
    _prepare(tmp)
    made = dispatch("owner-a", "label_create", {
        "media": "100x50",
        "name": "Свой",
        "layout": {"placement": "center", "lines": [{"text": "LABEL-01", "role": "primary"}]},
    })
    assert made["ok"], made.get("error")
    prepared = dispatch("owner-a", "print_prepare", {
        "draft_id": made["draft_id"],
        "revision": made["revision"],
        "copies": 1,
        "idempotency_key": "own-prepare",
    })
    assert prepared["ok"], prepared.get("error")
    job_id = prepared["jobs"][0]["id"]
    hidden = dispatch("owner-b", "print_status", {"job_id": job_id})
    assert hidden["ok"] is False and hidden["status"] == "UNKNOWN"
    cancelled = dispatch("owner-b", "print_cancel", {"job_id": job_id})
    assert cancelled["ok"] is False and cancelled["status"] == "UNKNOWN"
    history = dispatch("owner-b", "print_history", {})
    assert history["ok"] and all(item["id"] != job_id for item in history["jobs"])
    own = dispatch("owner-a", "print_status", {"job_id": job_id})
    assert own["ok"] and own["job"]["id"] == job_id
    with connect(tmp) as conn:
        status = conn.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()["status"]
    assert status != "CANCELLED"


if __name__ == "__main__":
    import tempfile
    for fn in (
        test_role_title_is_named,
        test_sample_pdf_prepares_without_printing,
        test_render_timeout_is_a_machine_code,
        test_partial_paper_is_not_full_confirmation,
        test_physical_accept_needs_the_page,
        test_other_client_cannot_see_or_cancel,
    ):
        folder = Path(tempfile.mkdtemp(prefix="enhance02-"))
        print(fn.__name__)
        fn(folder)
        print("ok", fn.__name__)
