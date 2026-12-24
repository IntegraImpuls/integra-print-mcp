"""File-backend smoke test. No printer and no network.

Usage:
  STUDIO_TRANSPORT=file .venv/bin/python scripts/smoke_file_backend.py
"""
from __future__ import annotations

import base64
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ["STUDIO_TRANSPORT"] = "file"
os.environ.pop("STUDIO_LP", None)
os.environ.pop("STUDIO_ENGINE", None)
os.environ.pop("STUDIO_FAULT", None)


def fail(message: str) -> None:
    raise SystemExit(message)


def sample_pdf() -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("RGB", (248, 350), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(ROOT / "static" / "fonts" / "PTSans-Regular.ttf"), 18)
    draw.text((16, 24), "Sample page", fill="black", font=font)
    draw.text((16, 56), "Образец", fill="black", font=font)
    raw = io.BytesIO()
    image.save(raw, format="PDF", resolution=72.0)
    return raw.getvalue()


def javascript_pdf() -> bytes:
    """Structurally readable PDF. qpdf must accept the objects and the gate must still reject JavaScript."""
    objects = {
        1: b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /JavaScript /JS (alert) >> >>",
        2: b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        4: b"<< /Length 44 >>\nstream\nBT /F1 12 Tf 72 720 Td (Hi) Tj ET\nendstream",
        5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    chunks = [b"%PDF-1.4\n"]
    offsets = {}
    for num in range(1, 6):
        offsets[num] = sum(len(part) for part in chunks)
        chunks.append(b"%d 0 obj\n%s\nendobj\n" % (num, objects[num]))
    xref_at = sum(len(part) for part in chunks)
    chunks.append(b"xref\n0 6\n0000000000 65535 f \n")
    for num in range(1, 6):
        chunks.append(b"%010d 00000 n \n" % offsets[num])
    chunks.append(b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref_at)
    return b"".join(chunks)


def prepare(data: Path) -> None:
    state = data / "media-state.json"
    state.write_text('{"installed_media_id": "THERMO-ECO-100x50"}', encoding="utf-8")
    os.environ["STUDIO_DATA"] = str(data)
    os.environ["STUDIO_MEDIA_STATE"] = str(state)
    os.environ["STUDIO_TRANSPORT"] = "file"
    os.environ["STUDIO_MCP_SECRET"] = "smoke-secret"
    os.environ["PRINT_PUBLIC_BASE"] = "http://127.0.0.1:8088"
    os.environ.pop("PRINT_MCP_CATALOG", None)


def layout(dispatch, name: str, key: str) -> dict:
    made = dispatch("smoke", "label_create", {
        "media": "100x50",
        "name": name,
        "lines": [{"text": name, "size_pt": 16, "w_mm": 40, "h_mm": 10}],
        "idempotency_key": key,
    })
    if not made.get("ok"):
        fail(f"label {name} failed: {made}")
    return made


def confirm_and_execute(dispatch, data: Path, token: str, key: str) -> dict:
    from studio.printflow import approve_token
    from studio.store import connect
    with connect(data) as conn:
        code = conn.execute("SELECT confirm_code FROM print_tokens WHERE token=?", (token,)).fetchone()["confirm_code"]
        problem = approve_token(conn, token, code)
    if problem:
        fail(problem)
    done = dispatch("smoke", "print_batch_execute", {"print_token": token, "idempotency_key": key})
    if not done.get("ok"):
        fail(f"execute failed: {done}")
    return done


def accept(data: Path, url_token: str, received: str) -> str:
    from studio.web import create_app
    app = create_app(data)
    app.config["TESTING"] = True
    client = app.test_client()
    page = client.get("/print/accept/" + url_token)
    if page.status_code != 200 or "принтер" not in page.get_data(as_text=True):
        fail("accept page did not explain that it does not print")
    body = page.get_data(as_text=True)
    if 'value="ПРИНЯТО"' in body:
        fail("accept page prefilled the phrase")
    posted = client.post("/print/accept/" + url_token, data={"phrase": "ПРИНЯТО", "received": received})
    return posted.get_data(as_text=True)


def child_history(data: Path) -> None:
    code = (
        "import os,sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        f"os.environ['STUDIO_DATA']={str(data)!r}\n"
        "os.environ['STUDIO_TRANSPORT']='file'\n"
        "os.environ.pop('STUDIO_LP', None)\n"
        "from studio.mcpapi import dispatch\n"
        "body = dispatch('smoke', 'print_history', {})\n"
        "assert body.get('ok') and body.get('jobs'), body\n"
        "print('history', len(body['jobs']))\n"
    )
    env = os.environ.copy()
    env["STUDIO_TRANSPORT"] = "file"
    env.pop("STUDIO_LP", None)
    proc = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), env=env, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        fail(proc.stdout + proc.stderr)
    if "history" not in proc.stdout:
        fail(proc.stdout)


def main() -> None:
    from studio.mcpapi import dispatch
    data = Path(tempfile.mkdtemp(prefix="integra-smoke-"))
    prepare(data)
    created = dispatch("smoke", "document_create", {
        "title": "Sample page",
        "text": "Sample page\nОбразец",
        "idempotency_key": "smoke-a4",
    })
    if not created.get("ok"):
        fail(f"A4 create failed: {created}")
    if created.get("source") != "client_bytes" or created.get("synthetic") is not True:
        fail("created page lost synthetic or source")
    preview = dispatch("smoke", "document_preview", {"document_id": created["document_id"], "page": 1})
    if not preview.get("ok") or not preview.get("png_base64"):
        fail("Cyrillic preview missing")
    if shutil.which("pdftoppm"):
        imported = dispatch("smoke", "document_import", {
            "pdf_base64": base64.b64encode(sample_pdf()).decode(),
            "mime": "application/pdf",
            "title": "Sample page",
            "idempotency_key": "smoke-pdf",
        })
        if not imported.get("ok"):
            fail(f"safe PDF rejected: {imported}")
        if imported.get("source") != "client_bytes" or imported.get("synthetic") is not True:
            fail("import catalog flags missing")
    else:
        print("skip safe PDF import: pdftoppm missing")
    blocked = dispatch("smoke", "document_import", {
        "pdf_base64": base64.b64encode(javascript_pdf()).decode(),
        "idempotency_key": "smoke-js",
    })
    if blocked.get("ok") or blocked.get("error_code") != "PDF_ACTIVE_CONTENT":
        fail(f"JavaScript PDF was not rejected: {blocked}")
    one = layout(dispatch, "Sample", "smoke-one")
    if one.get("status") != "DRAFT":
        fail(one)
    names = ("ALPHA", "BETA", "GAMMA")
    drafts = [layout(dispatch, name, "smoke-" + name.lower()) for name in names]
    batch = dispatch("smoke", "print_batch_create", {
        "name": "ALPHA BETA GAMMA",
        "media": "100x50",
        "printer": "tsc-te200",
        "items": [
            {"draft_id": item["draft_id"], "revision": item["revision"], "copies": 1}
            for item in drafts
        ],
        "idempotency_key": "smoke-batch",
    })
    if not batch.get("ok") or batch.get("layouts") != 3:
        fail(batch)
    prepared = dispatch("smoke", "print_batch_prepare", {
        "batch_id": batch["batch_id"],
        "idempotency_key": "smoke-prepare",
    })
    if not prepared.get("ok") or prepared.get("status") != "AWAITING_CONFIRMATION":
        fail(prepared)
    token = prepared["print_token"]
    from studio.store import connect
    with connect(data) as conn:
        conn.execute("UPDATE print_tokens SET expires_at=? WHERE token=?", ("2000-01-01 00:00:00", token))
        conn.commit()
    expired = dispatch("smoke", "print_batch_execute", {"print_token": token})
    if expired.get("ok"):
        fail("expired token executed")
    refreshed = dispatch("smoke", "print_consent_refresh", {"print_token": token, "idempotency_key": "smoke-refresh"})
    if not refreshed.get("ok") or refreshed["print_token"] == token:
        fail(refreshed)
    done = confirm_and_execute(dispatch, data, refreshed["print_token"], "smoke-run")
    if done.get("status") != "ACCEPTED_FILE" or done.get("paper_out_confirmed") is not False:
        fail(done)
    repeat = dispatch("smoke", "print_batch_execute", {"print_token": refreshed["print_token"]})
    if repeat.get("status") != "ACCEPTED_FILE":
        fail(repeat)
    with connect(data) as conn:
        before = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
    parallel_layout = layout(dispatch, "Sample", "smoke-parallel-label")
    parallel = dispatch("smoke", "print_batch_prepare", {
        "name": "Sample",
        "media": "100x50",
        "items": [{"draft_id": parallel_layout["draft_id"], "revision": parallel_layout["revision"], "copies": 2}],
        "idempotency_key": "smoke-parallel",
    })
    with connect(data) as conn:
        code = conn.execute(
            "SELECT confirm_code FROM print_tokens WHERE token=?",
            (parallel["print_token"],),
        ).fetchone()["confirm_code"]
        from studio.printflow import approve_token
        assert approve_token(conn, parallel["print_token"], code) is None
    results = []

    def run():
        results.append(dispatch("smoke", "print_batch_execute", {"print_token": parallel["print_token"]}))

    threads = [threading.Thread(target=run), threading.Thread(target=run)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if len(results) != 2 or not all(item.get("ok") for item in results):
        fail(f"concurrent execute failed: {results}")
    with connect(data) as conn:
        after = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
    if after != before + 2:
        fail(f"concurrent execute created jobs {before} -> {after}")
    issued = dispatch("smoke", "print_physical_confirm", {"batch_id": batch["batch_id"]})
    if not issued.get("ok") or issued.get("paper_out_confirmed") is not False or "accept_url" not in issued:
        fail(issued)
    full = accept(data, issued["accept_token"], "3")
    if "записан" not in full.casefold():
        fail(full)
    status = dispatch("smoke", "print_batch_status", {"batch_id": batch["batch_id"]})
    if status.get("paper_out_confirmed") is not True:
        fail(status)
    partial_layout = [layout(dispatch, name + "2", "smoke-p-" + name.lower()) for name in names]
    partial_batch = dispatch("smoke", "print_batch_create", {
        "name": "partial",
        "media": "100x50",
        "items": [
            {"draft_id": item["draft_id"], "revision": item["revision"], "copies": 1}
            for item in partial_layout
        ],
        "idempotency_key": "smoke-partial-batch",
    })
    partial_prepared = dispatch("smoke", "print_batch_prepare", {
        "batch_id": partial_batch["batch_id"],
        "idempotency_key": "smoke-partial-prepare",
    })
    confirm_and_execute(dispatch, data, partial_prepared["print_token"], "smoke-partial-run")
    partial_issue = dispatch("smoke", "print_physical_confirm", {"batch_id": partial_batch["batch_id"]})
    partial_page = accept(data, partial_issue["accept_token"], "1")
    if "частичн" not in partial_page.casefold():
        fail(partial_page)
    partial_status = dispatch("smoke", "print_batch_status", {"batch_id": partial_batch["batch_id"]})
    if partial_status.get("paper_out_confirmed") is not False or partial_status["acceptance"]["partial"] is not True:
        fail(partial_status)
    child_history(data)
    print("smoke file backend ok")


if __name__ == "__main__":
    main()
