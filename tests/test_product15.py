"""Client-bytes transfer, pages, operator printers and both page languages."""
import base64
import io
import json
import os
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.convert import convert
from studio.i18n import language, text
from studio.intake import intake
from studio.mcpapi import dispatch
from studio.store import connect
from studio.web import create_app


def _prepare(tmp: Path) -> None:
    state = tmp / "media-state.json"
    state.write_text(json.dumps({"installed_media_id": "THERMO-ECO-100x50"}))
    os.environ["STUDIO_DATA"] = str(tmp)
    os.environ["STUDIO_MEDIA_STATE"] = str(state)
    os.environ["STUDIO_TRANSPORT"] = "file"
    os.environ["STUDIO_MCP_SECRET"] = "test-secret"
    os.environ.pop("STUDIO_LP", None)


def test_intake_rejects_a_url_and_accepts_bytes():
    blob = b"hello"
    digest = __import__("hashlib").sha256(blob).hexdigest()
    refused = intake("upload", "https://files.example/a.pdf", digest)
    assert refused["ok"] is False and refused["code"] == "URL_REJECTED"
    accepted = intake("upload", blob, digest)
    assert accepted["ok"] and accepted["source"] == "client_bytes" and accepted["calls_other_mcp"] is False


def test_text_conversion_strips_markup_and_office_does_not_spawn_without_soffice():
    html = b"<p>Hello</p><script>alert(1)</script>"
    converted = convert(html, filename="note.html")
    assert converted["ok"] and "alert" not in converted["text"] and "Hello" in converted["text"]
    office = convert(b"PK\x03\x04" + b"\x00" * 30, filename="sheet.xlsx", soffice_lookup=lambda _name: None)
    assert office["ok"] is False and office["code"] == "CONVERSION_UNAVAILABLE" and office["spawns_process"] is False


def test_multipage_text_and_png_import():
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        _prepare(tmp)
        body = "\n".join("# Heading %d\nParagraph %d with кириллица." % (index, index) for index in range(1, 40))
        created = dispatch("doc-test", "document_create", {"title": "Pages", "text": body, "idempotency_key": "pages"})
        assert created["ok"] and created["pages"] >= 2
        assert (tmp / "imports" / "preview" / f"{created['document_id']}-p2.png").is_file()
        image = Image.new("RGB", (80, 40), "white")
        encoded = io.BytesIO()
        image.save(encoded, format="PNG")
        imported = dispatch("doc-test", "document_import", {
            "content_base64": base64.b64encode(encoded.getvalue()).decode(),
            "display_name": "mark.png",
            "idempotency_key": "png-import",
        })
        assert imported["ok"] and imported["source"] == "client_bytes" and imported["mime"] == "application/pdf"
        original = tmp / "imports" / "blobs" / f"{imported['sha256']}.bin"
        printed = tmp / "imports" / "blobs" / f"{imported['print_sha256']}.pdf"
        assert original.is_file() and printed.is_file()
        assert not (tmp / "imports" / "blobs" / f"{imported['sha256']}.pdf").exists()
        again = dispatch("doc-test", "document_import", {
            "content_base64": base64.b64encode(encoded.getvalue()).decode(),
            "display_name": "mark.png",
            "idempotency_key": "png-import-again",
        })
        assert again["ok"] and again["document_id"] == imported["document_id"]
        assert (tmp / "imports" / "preview" / f"{imported['document_id']}-p1.png").is_file()
        first = base64.b64encode(b"abc").decode()
        second = base64.b64encode(b"def").decode()
        partial = dispatch("doc-test", "document_import", {
            "chunk_id": "abc123def4567890",
            "chunk_index": 0,
            "chunk_count": 2,
            "chunk_base64": first,
            "idempotency_key": "chunk-0",
        })
        assert partial["ok"] and partial["status"] == "PARTIAL"
        done = dispatch("doc-test", "document_import", {
            "chunk_id": "abc123def4567890",
            "chunk_index": 1,
            "chunk_count": 2,
            "chunk_base64": second,
            "display_name": "note.txt",
            "idempotency_key": "chunk-1",
        })
        assert done["ok"] and done["status"] == "stored"


def test_operator_label_preview_does_not_write_tspl():
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        _prepare(tmp)
        (tmp / "printers.json").write_text(json.dumps({
            "printers": [{"id": "office-label", "name": "Office label", "kind": "label", "queue": "Office-Label"}]
        }), encoding="utf-8")
        created = dispatch("label-test", "label_create", {
            "media": "100x50",
            "name": "Sample",
            "lines": [{"text": "Sample", "size_pt": 14, "w_mm": 40, "h_mm": 10}],
            "idempotency_key": "label",
        })
        assert created["ok"]
        prepared = dispatch("label-test", "print_prepare", {
            "draft_id": created["draft_id"],
            "revision": created["revision"],
            "printer": "office-label",
            "idempotency_key": "preview-only",
        })
        assert prepared["ok"] and prepared["status"] == "PREVIEW_ONLY" and prepared["sent"] is False
        assert list((tmp / "spool").glob("*.tspl")) == [] if (tmp / "spool").is_dir() else True


def test_office_name_is_not_an_argument_and_zip_paths_are_refused():
    import io
    import zipfile
    from studio import officeconv
    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("../x.txt", "no")
    refused = officeconv.execute_office(bad.getvalue(), "docx", "-env:UserInstallation=file:///tmp/x")
    assert refused["ok"] is False and refused["code"] == "INVALID_OFFICE" and refused["executed"] is False
    good = io.BytesIO()
    with zipfile.ZipFile(good, "w") as archive:
        archive.writestr("word/document.xml", "<p/>")
    seen = {}
    real_which = officeconv.shutil.which
    real_popen = officeconv.subprocess.Popen

    def fake_which(name: str):
        if name in {"soffice", "unshare", "prlimit"}:
            return "/usr/bin/" + name
        return None

    class FakeProc:
        def __init__(self, argv, **_kwargs):
            seen["argv"] = list(argv)
            wrapper = next(part for part in argv if str(part).endswith("/run-convert"))
            seen["wrapper"] = Path(wrapper).read_text(encoding="utf-8")
            out = Path(argv[argv.index("--outdir") + 1])
            (out / "document.pdf").write_bytes(b"%PDF-1.4\n%\n")

        def communicate(self, timeout=None):
            return b"", b""

    officeconv.shutil.which = fake_which
    officeconv.subprocess.Popen = FakeProc
    custom = Path(tempfile.mkdtemp(prefix="integra-data-"))
    previous = os.environ.get("STUDIO_DATA")
    os.environ["STUDIO_DATA"] = str(custom)
    try:
        converted = officeconv.execute_office(good.getvalue(), "docx", "-env:EVIL")
    finally:
        if previous is None:
            os.environ.pop("STUDIO_DATA", None)
        else:
            os.environ["STUDIO_DATA"] = previous
        officeconv.shutil.which = real_which
        officeconv.subprocess.Popen = real_popen
        custom.rmdir()
    hides = []
    argv = seen["argv"]
    index = 0
    while index < len(argv):
        if argv[index] == "--hide" and index + 1 < len(argv):
            hides.append(argv[index + 1])
            index += 2
            continue
        index += 1
    assert converted["ok"] is True and converted["network_isolated"] is True and converted["mount_isolated"] is True
    assert argv[0].endswith("prlimit") and "--mount" in argv and "--net" in argv
    assert argv[-1] == "document.docx"
    assert any(part.endswith("/soffice") for part in argv)
    assert any(part.endswith("/run-convert") for part in argv)
    assert all("EVIL" not in str(part) for part in argv)
    assert str(custom.resolve()) in hides
    assert "/tmp" not in hides and "/" not in hides and "/private/tmp" not in hides
    assert str(custom.resolve()) not in seen["wrapper"]
    assert "/var/lib/integra-print" not in seen["wrapper"]
    officeconv.shutil.which = fake_which
    officeconv.subprocess.Popen = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("soffice started"))
    os.environ["STUDIO_DATA"] = "/tmp"
    try:
        exposed = officeconv.execute_office(good.getvalue(), "docx", "note.docx")
    finally:
        if previous is None:
            os.environ.pop("STUDIO_DATA", None)
        else:
            os.environ["STUDIO_DATA"] = previous
        officeconv.shutil.which = real_which
        officeconv.subprocess.Popen = real_popen
    assert exposed["ok"] is False and exposed["executed"] is False and exposed["code"] == "CONVERSION_FAILED"
    officeconv.shutil.which = lambda name: "/usr/bin/soffice" if name == "soffice" else None
    officeconv.subprocess.Popen = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("soffice started"))
    try:
        blocked = officeconv.execute_office(good.getvalue(), "docx", "note.docx")
    finally:
        officeconv.shutil.which = real_which
        officeconv.subprocess.Popen = real_popen
    assert blocked["ok"] is False and blocked["code"] == "CONVERSION_UNAVAILABLE" and blocked["executed"] is False


def test_confirm_page_has_english():
    assert language("en-US,en;q=0.8", "") == "en"
    assert language("", "ru") == "ru"
    assert "Print confirmation" == text("en", "confirm", "document_title")
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        _prepare(tmp)
        created = dispatch("label-test", "label_create", {
            "media": "100x50",
            "name": "Page",
            "lines": [{"text": "Page", "size_pt": 14, "w_mm": 40, "h_mm": 10}],
            "idempotency_key": "page-label",
        })
        prepared = dispatch("label-test", "print_prepare", {
            "draft_id": created["draft_id"],
            "revision": created["revision"],
            "printer": "tsc-te200",
            "idempotency_key": "page-prepare",
        })
        assert prepared["ok"]
        app = create_app(tmp)
        client = app.test_client()
        page = client.get(prepared["confirm_url"] + "?lang=en")
        assert page.status_code == 200
        body = page.get_data(as_text=True)
        assert "Print confirmation" in body and 'lang="en"' in body
        with connect(tmp) as conn:
            count = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
        assert count >= 1


if __name__ == "__main__":
    test_intake_rejects_a_url_and_accepts_bytes()
    test_text_conversion_strips_markup_and_office_does_not_spawn_without_soffice()
    test_multipage_text_and_png_import()
    test_operator_label_preview_does_not_write_tspl()
    test_office_name_is_not_an_argument_and_zip_paths_are_refused()
    test_confirm_page_has_english()
    print("product15 ok")
