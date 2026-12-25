"""Batch consent, document import and permission expiry. File transport only."""
import base64
import io
import json
import os
import re
import sys
import threading
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.mcpapi import dispatch
from studio.printflow import approve_token
from studio.store import connect
from studio.web import create_app

COPIES = [6, 10, 10, 5, 3, 5, 5, 4]


def _prepare(tmp: Path):
    state = tmp / "media-state.json"
    state.write_text(json.dumps({"installed_media_id": "THERMO-ECO-100x50"}))
    os.environ["STUDIO_DATA"] = str(tmp)
    os.environ["STUDIO_MEDIA_STATE"] = str(state)
    os.environ["STUDIO_TRANSPORT"] = "file"
    os.environ["STUDIO_MCP_SECRET"] = "test-secret"
    os.environ.pop("STUDIO_LP", None)
    os.environ.pop("STUDIO_ENGINE", None)
    os.environ.pop("STUDIO_FAULT", None)
    os.environ.pop("PRINT_MCP_CATALOG", None)
    return state


def _layout(name: str, key: str) -> dict:
    return dispatch("batch-test", "label_create", {
        "media": "100x50",
        "name": name,
        "lines": [{"text": name, "size_pt": 14, "w_mm": 60, "h_mm": 10}],
        "idempotency_key": key,
    })


def _items(layouts: list[dict]) -> list[dict]:
    return [
        {"draft_id": item["draft_id"], "revision": item["revision"], "copies": copies}
        for item, copies in zip(layouts, COPIES)
    ]


def test_batch_one_consent_and_no_reprint(tmp: Path):
    _prepare(tmp)
    layouts = [_layout("Тест %d" % index, "layout-%d" % index) for index in range(1, 9)]
    assert all(item["ok"] for item in layouts)
    created = dispatch("batch-test", "print_batch_create", {
        "name": "Партия 48",
        "media": "100x50",
        "printer": "tsc-te200",
        "items": _items(layouts),
        "idempotency_key": "batch-create",
    })
    assert created["ok"] and created["status"] == "VALIDATED"
    assert created["layouts"] == 8 and created["total_copies"] == 48
    prepared = dispatch("batch-test", "print_batch_prepare", {
        "batch_id": created["batch_id"],
        "idempotency_key": "batch-prepare",
    })
    assert prepared["ok"] and prepared["status"] == "AWAITING_CONFIRMATION"
    assert prepared["layouts"] == 8 and prepared["total_copies"] == 48
    assert len(prepared["previews"]) == 8
    again = dispatch("batch-test", "print_batch_prepare", {
        "batch_id": created["batch_id"],
        "items": _items(layouts),
        "media": "100x50",
        "idempotency_key": "batch-prepare",
    })
    assert again["duplicate"] is True and again["print_token"] == prepared["print_token"]
    with connect(tmp) as conn:
        jobs = conn.execute("SELECT COUNT(*) AS n FROM jobs WHERE status='AWAITING_CONFIRMATION'").fetchone()["n"]
    assert jobs == 48
    app = create_app(tmp)
    app.config["TESTING"] = True
    client = app.test_client()
    page = client.get("/print/confirm/" + prepared["print_token"])
    body = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "Подтверждение партии" in body
    assert "Общий тираж: 48" in body
    for index in range(1, 9):
        assert "Тест %d" % index in body
    code = re.search(r'id="job-code"[^>]*>([^<]+)', body).group(1)
    posted = client.post("/print/confirm/" + prepared["print_token"], data={"phrase": code})
    assert "Партия" in posted.get_data(as_text=True) or "подтверждено" in posted.get_data(as_text=True).casefold()
    denied = dispatch("batch-test", "print_batch_execute", {
        "print_token": prepared["print_token"],
        "confirmed": True,
        "idempotency_key": "batch-deny",
    })
    assert denied["ok"] is False and denied["sent"] is False
    with connect(tmp) as conn:
        before = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
    done = dispatch("batch-test", "print_batch_execute", {
        "print_token": prepared["print_token"],
        "idempotency_key": "batch-run",
    })
    assert done["ok"] and done["status"] == "ACCEPTED_FILE"
    assert len(done["sent_jobs"]) == 48 and done["unsent"] == []
    assert done["paper_out_confirmed"] is False
    repeat = dispatch("batch-test", "print_batch_execute", {"print_token": prepared["print_token"]})
    assert repeat["status"] == "ACCEPTED_FILE"
    with connect(tmp) as conn:
        after = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
        states = {row["status"] for row in conn.execute("SELECT status FROM jobs")}
    assert after == before
    assert states == {"accepted_file"}
    status = dispatch("batch-test", "print_batch_status", {"batch_id": created["batch_id"]})
    assert status["total_copies"] == 48 and len(status["jobs"]) == 48


def test_consent_expiry_refresh_and_old_token(tmp: Path):
    _prepare(tmp)
    made = _layout("Срок", "layout-ttl")
    prepared = dispatch("batch-test", "print_batch_prepare", {
        "name": "Срок",
        "media": "100x50",
        "items": [{"draft_id": made["draft_id"], "revision": made["revision"], "copies": 2}],
        "idempotency_key": "ttl-prepare",
    })
    assert prepared["review_minutes"] == 20
    token = prepared["print_token"]
    with connect(tmp) as conn:
        conn.execute("UPDATE print_tokens SET expires_at=? WHERE token=?", ("2000-01-01 00:00:00", token))
        conn.commit()
    expired = dispatch("batch-test", "print_batch_execute", {"print_token": token})
    assert expired["ok"] is False
    refreshed = dispatch("batch-test", "print_consent_refresh", {"print_token": token, "idempotency_key": "ttl-refresh"})
    assert refreshed["ok"] and refreshed["print_token"] != token
    assert refreshed["job_ids"] == prepared["items"][0]["job_ids"]
    with connect(tmp) as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
        old = conn.execute("SELECT expires_at, used_at FROM print_tokens WHERE token=?", (token,)).fetchone()
    assert count == 2 and old["expires_at"] == "2000-01-01 00:00:00" and old["used_at"] is None
    with connect(tmp) as conn:
        problem = approve_token(conn, refreshed["print_token"], refreshed["print_token"])
    assert problem
    with connect(tmp) as conn:
        code = conn.execute("SELECT confirm_code FROM print_tokens WHERE token=?", (refreshed["print_token"],)).fetchone()["confirm_code"]
        assert approve_token(conn, refreshed["print_token"], code) is None
        conn.execute(
            "UPDATE print_tokens SET execute_until=? WHERE token=?",
            ("2000-01-01 00:00:00", refreshed["print_token"]),
        )
        conn.commit()
    late = dispatch("batch-test", "print_batch_execute", {"print_token": refreshed["print_token"]})
    assert late["status"] == "EXPIRED" and late.get("sent") is not True
    with connect(tmp) as conn:
        still = conn.execute("SELECT COUNT(*) AS n FROM jobs WHERE status='accepted_file'").fetchone()["n"]
    assert still == 0


def test_partial_unknown_and_parallel(tmp: Path):
    _prepare(tmp)
    first = _layout("Часть A", "part-a")
    second = _layout("Часть B", "part-b")
    prepared = dispatch("batch-test", "print_batch_prepare", {
        "name": "Сбой",
        "media": "100x50",
        "items": [
            {"draft_id": first["draft_id"], "revision": first["revision"], "copies": 1},
            {"draft_id": second["draft_id"], "revision": second["revision"], "copies": 1},
        ],
        "idempotency_key": "fault-prepare",
    })
    with connect(tmp) as conn:
        code = conn.execute("SELECT confirm_code FROM print_tokens WHERE token=?", (prepared["print_token"],)).fetchone()["confirm_code"]
        assert approve_token(conn, prepared["print_token"], code) is None
    os.environ["STUDIO_FAULT"] = "partial"
    partial = dispatch("batch-test", "print_batch_execute", {"print_token": prepared["print_token"]})
    os.environ.pop("STUDIO_FAULT", None)
    assert partial["status"] == "PARTIALLY_SENT"
    assert len(partial["sent_jobs"]) == 1
    assert any(job["status"] == "FAILED" for job in partial["unsent"])
    retry = dispatch("batch-test", "print_batch_execute", {"print_token": prepared["print_token"]})
    assert len(retry["sent_jobs"]) == 2
    assert {job["id"] for job in retry["sent_jobs"]} >= {job["id"] for job in partial["sent_jobs"]}
    third = _layout("Неизвестно", "part-c")
    unknown_prep = dispatch("batch-test", "print_batch_prepare", {
        "name": "Неизвестно",
        "media": "100x50",
        "items": [{"draft_id": third["draft_id"], "revision": third["revision"], "copies": 1}],
        "idempotency_key": "unknown-prepare",
    })
    with connect(tmp) as conn:
        code = conn.execute("SELECT confirm_code FROM print_tokens WHERE token=?", (unknown_prep["print_token"],)).fetchone()["confirm_code"]
        assert approve_token(conn, unknown_prep["print_token"], code) is None
    os.environ["STUDIO_FAULT"] = "unknown"
    unknown = dispatch("batch-test", "print_batch_execute", {"print_token": unknown_prep["print_token"]})
    os.environ.pop("STUDIO_FAULT", None)
    assert unknown["status"] == "DELIVERY_UNKNOWN"
    again = dispatch("batch-test", "print_batch_execute", {"print_token": unknown_prep["print_token"]})
    assert again["delivery_unknown"] and again["sent_jobs"] == []
    parallel_layout = _layout("Параллель", "part-d")
    parallel = dispatch("batch-test", "print_batch_prepare", {
        "name": "Параллель",
        "media": "100x50",
        "items": [{"draft_id": parallel_layout["draft_id"], "revision": parallel_layout["revision"], "copies": 2}],
        "idempotency_key": "parallel-prepare",
    })
    with connect(tmp) as conn:
        code = conn.execute("SELECT confirm_code FROM print_tokens WHERE token=?", (parallel["print_token"],)).fetchone()["confirm_code"]
        assert approve_token(conn, parallel["print_token"], code) is None
        before = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
    results = []

    def run():
        results.append(dispatch("batch-test", "print_batch_execute", {"print_token": parallel["print_token"]}))

    threads = [threading.Thread(target=run), threading.Thread(target=run)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    with connect(tmp) as conn:
        after = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
        accepted = conn.execute(
            "SELECT COUNT(*) AS n FROM jobs WHERE status='accepted_file' AND id IN (%s)" % ",".join("?" * len(parallel["items"][0]["job_ids"])),
            parallel["items"][0]["job_ids"],
        ).fetchone()["n"]
    assert after == before
    assert accepted == 2
    assert len(results) == 2 and all(item.get("ok") for item in results)


def test_purge_unlinks_import_files(tmp: Path):
    _prepare(tmp)
    created = dispatch("purge-test", "document_create", {
        "title": "Временный",
        "text": "Очистка временного файла.",
        "idempotency_key": "purge-create",
    })
    assert created["ok"]
    doc_id = created["document_id"]
    digest = created["sha256"]
    blob = tmp / "imports" / "blobs" / f"{digest}.pdf"
    preview = tmp / "imports" / "preview" / f"{doc_id}-p1.png"
    assert blob.is_file() and preview.is_file()
    keeper = "ab" * 16
    with connect(tmp) as conn:
        conn.execute(
            "UPDATE imported_docs SET created_at=? WHERE id=?",
            ("2000-01-01 00:00:00", doc_id),
        )
        conn.execute(
            """INSERT INTO imported_docs
               (id, sha256, title, kind, pages, client_id, created_at, status, width_mm, height_mm)
               VALUES (?, ?, 'keeper', 'created', 1, 'purge-test', ?, 'stored', 210, 297)""",
            (keeper, digest, "2099-01-01 00:00:00"),
        )
        conn.commit()
    listed = dispatch("purge-test", "print_batch_list", {})
    assert listed["ok"]
    assert not preview.exists()
    assert blob.is_file()
    with connect(tmp) as conn:
        conn.execute("UPDATE imported_docs SET created_at=? WHERE id=?", ("2000-01-01 00:00:00", keeper))
        conn.commit()
    dispatch("purge-test", "print_batch_list", {})
    assert not blob.exists()
    with connect(tmp) as conn:
        left = conn.execute("SELECT COUNT(*) AS n FROM imported_docs").fetchone()["n"]
    assert left == 0


def _javascript_pdf() -> bytes:
    """A qpdf-readable one-page PDF whose catalog opens a JavaScript action."""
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


def test_documents_and_rejects(tmp: Path):
    _prepare(tmp)
    created = dispatch("doc-test", "document_create", {
        "title": "Проверка",
        "text": "Проверка кириллицы. Строка два.",
        "idempotency_key": "doc-create",
    })
    assert created["ok"] and created["pages"] == 1 and created["width_mm"] == 210
    meta = dispatch("doc-test", "document_get_metadata", {"document_id": created["document_id"]})
    assert meta["ok"] and meta["document"]["sha256"] == created["sha256"]
    preview = dispatch("doc-test", "document_preview", {"document_id": created["document_id"], "page": 1})
    assert preview["ok"] and preview["png_base64"]
    foreign = dispatch("other-client", "document_get_metadata", {"document_id": created["document_id"]})
    assert foreign["ok"] is False
    prepared = dispatch("doc-test", "document_prepare", {
        "document_id": created["document_id"],
        "pages": [1],
        "copies": 1,
        "printer": "canon-mp495",
        "idempotency_key": "doc-prepare",
    })
    assert prepared["ok"] and prepared["printer"] == "canon-mp495" and prepared["status"] == "AWAITING_CONFIRMATION"
    assert prepared.get("warnings") == []
    link = dispatch("doc-test", "document_import", {"pdf_base64": "https://files.example/secret.pdf", "idempotency_key": "doc-url"})
    assert link["ok"] is False
    banned = dispatch("doc-test", "document_import", {"pdf_base64": "QQ==", "url": "https://files.example/a.pdf"})
    assert banned["ok"] is False
    active = base64.b64encode(_javascript_pdf()).decode()
    blocked = dispatch("doc-test", "document_import", {"pdf_base64": active, "idempotency_key": "doc-js"})
    assert blocked["ok"] is False and blocked.get("error_code") == "PDF_ACTIVE_CONTENT"
    image = Image.new("RGB", (200, 280), "white")
    raw = io.BytesIO()
    image.save(raw, format="PDF", resolution=72.0)
    imported = dispatch("doc-test", "document_import", {
        "pdf_base64": base64.b64encode(raw.getvalue()).decode(),
        "mime": "application/pdf",
        "title": "Синтетика",
        "idempotency_key": "doc-pdf",
    })
    if imported["ok"]:
        assert imported["sha256"] and imported["pages"] >= 1
        assert "http" not in json.dumps({key: value for key, value in imported.items() if key != "note"})
        removed = dispatch("doc-test", "document_delete", {"document_id": imported["document_id"]})
        assert removed["ok"] and removed["status"] == "DELETED"
        gone = dispatch("doc-test", "document_import_status", {"document_id": imported["document_id"]})
        assert gone["ok"] is False
    else:
        assert "недоступен" in imported["error"] or "не разобраны" in imported["error"]
    deleted = dispatch("doc-test", "document_delete", {"document_id": created["document_id"]})
    assert deleted["ok"] is False or deleted["status"] == "DELETED"
    if prepared["ok"]:
        with connect(tmp) as conn:
            row = conn.execute("SELECT status FROM mcp_docjobs WHERE id=?", (prepared["job_id"],)).fetchone()
        assert row["status"] in {"AWAITING_CONFIRMATION", "CONFIRMED", "CANCELLED"}


if __name__ == "__main__":
    import tempfile
    for fn in (
        test_batch_one_consent_and_no_reprint,
        test_consent_expiry_refresh_and_old_token,
        test_partial_unknown_and_parallel,
        test_purge_unlinks_import_files,
        test_documents_and_rejects,
    ):
        folder = Path(tempfile.mkdtemp(prefix="enhance-"))
        print(fn.__name__)
        fn(folder)
        print("ok", fn.__name__)
