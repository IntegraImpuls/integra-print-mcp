"""qpdf is the acceptance authority. The byte scanner remains a name-level check."""
import os
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.enhance import _reject_pdf
from studio.pdfguard import inspect_pdf, legacy_byte_hits


def _page(extra: bytes = b"", trailer: bytes = b"<< /Root 1 0 R >>") -> bytes:
    return (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Count 1 /Kids [3 0 R] >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >>\nendobj\n"
        + extra
        + b"trailer\n"
        + trailer
        + b"\n%%EOF\n"
    )


def _pack(objects: dict[int, bytes]) -> bytes:
    chunks = [b"%PDF-1.4\n"]
    offsets = {}
    last = max(objects)
    for num in range(1, last + 1):
        offsets[num] = sum(len(part) for part in chunks)
        chunks.append(b"%d 0 obj\n%s\nendobj\n" % (num, objects.get(num, b"<< >>")))
    xref_at = sum(len(part) for part in chunks)
    lines = [b"xref\n0 %d\n" % (last + 1), b"0000000000 65535 f \n"]
    for num in range(1, last + 1):
        lines.append(b"%010d 00000 n \n" % offsets[num])
    chunks.append(b"".join(lines))
    chunks.append(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (last + 1, xref_at)
    )
    return b"".join(chunks)


def _stream(body: bytes) -> bytes:
    return b"<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body)


def _plain(catalog: bytes | None = None, contents: bytes | None = None, extra: dict | None = None) -> bytes:
    drawn = contents if contents is not None else b"BT /F1 12 Tf 72 720 Td (Hi) Tj ET\n"
    objects = {
        1: catalog or b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        4: _stream(drawn),
        5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    if extra:
        objects.update(extra)
    return _pack(objects)


def test_font_subset_is_not_an_action():
    raw = _page(b"4 0 obj\n<< /Type /FontDescriptor /FontName /AAAAAA+ArialMT >>\nendobj\n")
    report = inspect_pdf(raw)
    assert "/AAAAAA+ArialMT" in report.names
    assert "/AA" not in report.names
    assert report.dangerous == []
    assert "/aa" in legacy_byte_hits(raw)
    message, code, pages = _reject_pdf(_plain(extra={6: b"<< /Type /FontDescriptor /FontName /AAAAAA+ArialMT >>"}))
    assert message is None and code == "" and pages == 1


def test_exact_javascript_is_rejected():
    blob = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /JavaScript /JS (alert) >> >>")
    message, code, _pages = _reject_pdf(blob)
    assert code == "PDF_ACTIVE_CONTENT"
    assert "активное" in message
    loose = _page(b"4 0 obj\n<< /S /JavaScript /JS (alert) /AA << /O 4 0 R >> >>\nendobj\n")
    assert _reject_pdf(loose)[1] == "PDF_ACTIVE_CONTENT"


def test_qpdf_stdout_cap_rejects_before_parse():
    import stat
    import tempfile
    script = (
        "#!/bin/sh\n"
        "python3 -c 'import sys; sys.stdout.buffer.write(b\"x\"*(17*1024*1024))'\n"
    )
    with tempfile.TemporaryDirectory() as raw:
        path = Path(raw) / "qpdf"
        path.write_text(script, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
        info = Path(raw) / "pdfinfo"
        info.write_text("#!/bin/sh\nprintf 'Pages: 1\\n'\n", encoding="utf-8")
        info.chmod(info.stat().st_mode | stat.S_IEXEC)
        previous_qpdf = os.environ.get("QPDF_BIN")
        previous_info = os.environ.get("PDFINFO_BIN")
        os.environ["QPDF_BIN"] = str(path)
        os.environ["PDFINFO_BIN"] = str(info)
        try:
            message, code, pages = _reject_pdf(_plain())
        finally:
            if previous_qpdf is None:
                os.environ.pop("QPDF_BIN", None)
            else:
                os.environ["QPDF_BIN"] = previous_qpdf
            if previous_info is None:
                os.environ.pop("PDFINFO_BIN", None)
            else:
                os.environ["PDFINFO_BIN"] = previous_info
    assert code == "PDF_SIZE_LIMIT"
    assert pages == 0
    assert "большой" in message


def test_javascript_inside_a_content_stream_is_text():
    message, code, pages = _reject_pdf(_plain(contents=b"(the letters /JavaScript are drawn)\n"))
    assert message is None and code == "" and pages == 1


def test_javascript_inside_object_stream_is_rejected():
    inner = b"<< /S /JavaScript /JS (alert) >>"
    compressed = zlib.compress(inner)
    stream = (
        b"4 0 obj\n<< /Type /ObjStm /N 1 /First 8 /Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream\nendobj\n"
        % (len(compressed), compressed)
    )
    assert _reject_pdf(_page(stream))[1] in {"PDF_ACTIVE_CONTENT", "PDF_INVALID"}


def test_uri_and_openaction_without_script_pass():
    blob = _plain(
        extra={
            6: b"<< /Type /Action /S /URI /URI (https://example.com) >>",
        }
    )
    # A catalog GoTo is navigation, not script.
    goto = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /GoTo /D [3 0 R /Fit] >> >>")
    assert _reject_pdf(blob)[1] == ""
    assert _reject_pdf(goto)[1] == ""
    script = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /URI /URI (javascript:app.alert\\(1\\)) >> >>")
    assert _reject_pdf(script)[1] == "PDF_ACTIVE_CONTENT"
    hex_uri = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /URI /URI <6A6176617363726970743A616C657274283129> >> >>")
    assert _reject_pdf(hex_uri)[1] == "PDF_ACTIVE_CONTENT"
    chained = _plain(
        b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /GoTo /D [3 0 R /Fit] /Next << /S /URI /URI (javascript:app.alert\\(1\\)) >> >> >>"
    )
    assert _reject_pdf(chained)[1] == "PDF_ACTIVE_CONTENT"
    local = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /URI /URI (file:///tmp/x) >> >>")
    assert _reject_pdf(local)[1] == "PDF_ACTIVE_CONTENT"
    data_uri = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /URI /URI (data:text/html,<script>alert\\(1\\)</script>) >> >>")
    assert _reject_pdf(data_uri)[1] == "PDF_ACTIVE_CONTENT"
    nulled = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /URI /URI (javascript:app.alert\\(1\\)\\000) >> >>")
    assert _reject_pdf(nulled)[1] == "PDF_ACTIVE_CONTENT"
    spaced = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /URI /URI (java\\tscript:app.alert\\(1\\)) >> >>")
    assert _reject_pdf(spaced)[1] == "PDF_ACTIVE_CONTENT"
    hidden = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /URI /URI (\\376\\200javascript:app.alert\\(1\\)) >> >>")
    assert _reject_pdf(hidden)[1] == "PDF_ACTIVE_CONTENT"
    zwsp = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /URI /URI (\\342\\200\\213javascript:app.alert\\(1\\)) >> >>")
    assert _reject_pdf(zwsp)[1] == "PDF_ACTIVE_CONTENT"
    split = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /URI /URI (java\\342\\200\\213script:app.alert\\(1\\)) >> >>")
    assert _reject_pdf(split)[1] == "PDF_ACTIVE_CONTENT"
    attached = _plain(extra={
        6: b"<< /Type /FileAttachment /F (note.txt) /EF << /F 7 0 R >> >>",
        7: _stream(b"HELLO"),
    })
    assert _reject_pdf(attached)[1] == "PDF_ACTIVE_CONTENT"


def test_encrypt_launch_and_limits():
    encrypted = _page(trailer=b"<< /Root 1 0 R /Encrypt 9 0 R >>")
    assert _reject_pdf(encrypted)[1] in {"PDF_ENCRYPTED", "PDF_INVALID"}
    launch = _plain(extra={6: b"<< /S /Launch /F (calc) >>"})
    assert _reject_pdf(launch)[1] == "PDF_ACTIVE_CONTENT"
    huge = b"%PDF-" + b"0" * (8 * 1024 * 1024)
    assert _reject_pdf(huge)[1] == "PDF_SIZE_LIMIT"
    many = _pack({
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Count 21 /Kids [3 0 R 4 0 R 5 0 R 6 0 R 7 0 R 8 0 R 9 0 R 10 0 R 11 0 R 12 0 R 13 0 R 14 0 R 15 0 R 16 0 R 17 0 R 18 0 R 19 0 R 20 0 R 21 0 R 22 0 R 23 0 R] >>",
        **{
            num: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << >> >>"
            for num in range(3, 24)
        },
    })
    assert _reject_pdf(many)[1] == "PDF_PAGE_LIMIT"
    assert _reject_pdf(b"%PDF-1.4\nstream\n")[1] == "PDF_INVALID"


def test_real_encryption_is_rejected(tmp: Path | None = None):
    import subprocess
    import tempfile
    source = _plain()
    with tempfile.TemporaryDirectory() as raw:
        src = Path(raw) / "in.pdf"
        dst = Path(raw) / "enc.pdf"
        src.write_bytes(source)
        proc = subprocess.run(
            ["qpdf", "--encrypt", "reader", "owner", "256", "--", str(src), str(dst)],
            capture_output=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        assert _reject_pdf(dst.read_bytes())[1] == "PDF_ENCRYPTED"


def test_hex_escaped_actions_are_rejected():
    escaped = _page(b"4 0 obj\n<< /S /#4AavaScript /#4AS (alert) /OpenAction 4 0 R >>\nendobj\n")
    assert _reject_pdf(escaped)[1] in {"PDF_ACTIVE_CONTENT", "PDF_INVALID"}
    encrypted = _page(trailer=b"<< /Root 1 0 R /#45ncrypt 9 0 R >>")
    assert _reject_pdf(encrypted)[1] in {"PDF_ENCRYPTED", "PDF_INVALID"}
    lower = _plain(extra={6: b"<< /S /javascript >>"})
    assert _reject_pdf(lower)[1] == "PDF_ACTIVE_CONTENT"


def test_long_and_escaped_object_streams_are_scanned():
    inner = b"<< /S /JavaScript /JS (alert) >>"
    compressed = zlib.compress(inner)
    pad = b"/Pad (" + (b"A" * 2000) + b") "
    long = (
        b"4 0 obj\n<< /Type /ObjStm /N 1 /First 8 " + pad
        + b"/Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream\nendobj\n" % (len(compressed), compressed)
    )
    assert _reject_pdf(_page(long))[1] in {"PDF_ACTIVE_CONTENT", "PDF_INVALID"}
    escaped = (
        b"4 0 obj\n<< /Type /ObjStm /N 1 /First 8 /Length %d /Filter /Fl#61teDecode >>\nstream\n%s\nendstream\nendobj\n"
        % (len(compressed), compressed)
    )
    assert _reject_pdf(_page(escaped))[1] in {"PDF_ACTIVE_CONTENT", "PDF_INVALID"}
    hexed = inner.hex().encode() + b">"
    asciihex = (
        b"4 0 obj\n<< /Type /ObjStm /N 1 /First 8 /Length %d /Filter /ASCIIHexDecode >>\nstream\n%s\nendstream\nendobj\n"
        % (len(hexed), hexed)
    )
    assert _reject_pdf(_page(asciihex))[1] in {"PDF_ACTIVE_CONTENT", "PDF_INVALID"}


def test_indirect_object_stream_and_predictor_are_closed():
    inner = b"6 0 << /S /JavaScript /JS (alert) >>"
    compressed = zlib.compress(inner)
    indirect = (
        b"9 0 obj\n/ObjStm\nendobj\n"
        b"4 0 obj\n<< /Type 9 0 R /N 1 /First 4 /Filter /FlateDecode /Length %d >>\nstream\n%s\nendstream\nendobj\n"
        % (len(compressed), compressed)
    )
    assert _reject_pdf(_page(indirect))[1] in {"PDF_ACTIVE_CONTENT", "PDF_INVALID"}
    predicted = (
        b"4 0 obj\n<< /Type /ObjStm /N 1 /First 4 /Filter /FlateDecode /DecodeParms << /Predictor 12 >> /Length %d >>\nstream\n%s\nendstream\nendobj\n"
        % (len(compressed), compressed)
    )
    assert _reject_pdf(_page(predicted))[1] == "PDF_INVALID"


def test_conflicting_length_cannot_hide_an_action():
    payload = b"ABCDEF"
    clash = (
        b"4 0 obj\n<< /Length 6 /Length 4000 >>\nstream\n%s\nendstream\nendobj\n"
        b"5 0 obj\n<< /S /JavaScript /JS (alert) >>\nendobj\n" % payload
    )
    assert _reject_pdf(_page(clash))[1] in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    hidden = (
        b"4 0 obj\n<< /Length 4000 >>\nstream\n%s\nendstream\nendobj\n"
        b"5 0 obj\n<< /S /JavaScript /JS (alert) >>\nendobj\n" % payload
    )
    assert _reject_pdf(_page(hidden))[1] in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}


def _stream_hides(body: bytes, prefix: bytes = b"") -> str:
    payload = prefix + body
    chunks = [b"%PDF-1.4\n"]
    offsets = {}

    def put(num, item):
        offsets[num] = sum(len(part) for part in chunks)
        chunks.append(b"%d 0 obj\n%s\nendobj\n" % (num, item))

    put(1, b"<< /Type /Catalog /Pages 2 0 R /OpenAction 5 0 R >>")
    put(2, b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>")
    put(3, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] /Contents 4 0 R >>")
    offsets[4] = sum(len(part) for part in chunks)
    chunks.append(b"4 0 obj\n<< /Length %d >>\nstream\n" % len(payload))
    offsets[5] = offsets[4] + len(b"4 0 obj\n<< /Length %d >>\nstream\n" % len(payload)) + len(prefix)
    chunks.append(payload + b"endstream\nendobj\n")
    xref_at = sum(len(part) for part in chunks)
    lines = [b"0000000000 65535 f \n"]
    for num in range(1, 6):
        lines.append(b"%010d 00000 n \n" % offsets[num])
    chunks.append(
        b"xref\n0 6\n" + b"".join(lines) + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref_at
    )
    return _reject_pdf(b"".join(chunks))[1]


def _stream_hides_without_length(body: bytes) -> str:
    chunks = [b"%PDF-1.4\n"]
    offsets = {}

    def put(num, item):
        offsets[num] = sum(len(part) for part in chunks)
        chunks.append(b"%d 0 obj\n%s\nendobj\n" % (num, item))

    put(1, b"<< /Type /Catalog /Pages 2 0 R /OpenAction 5 0 R >>")
    put(2, b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>")
    put(3, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] /Contents 4 0 R >>")
    offsets[4] = sum(len(part) for part in chunks)
    header = b"4 0 obj\n<< >>\nstream\n"
    chunks.append(header)
    offsets[5] = offsets[4] + len(header)
    chunks.append(body + b"endstream\nendobj\n")
    xref_at = sum(len(part) for part in chunks)
    lines = [b"0000000000 65535 f \n"]
    for num in range(1, 6):
        lines.append(b"%010d 00000 n \n" % offsets[num])
    chunks.append(
        b"xref\n0 6\n" + b"".join(lines) + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref_at
    )
    return _reject_pdf(b"".join(chunks))[1]


def test_object_hidden_in_a_stream_is_rejected():
    action = b"<< /S /JavaScript /JS (hello) >>\n"
    gap = b"\n%pad\n" * 6
    assert _stream_hides(b"5 0 obj\n" + action + b"endstream\n" + gap + b"endobj\n", b"BT (Hi) Tj ET\n") in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    assert _stream_hides(b"5 0 obj\n" + action + b"endobj\n", b"BT (Hi) Tj ET\n") in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    assert _stream_hides(b"q 5 0 obj\n" + action + b"endobj\n") in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    assert _stream_hides(b"5\x0c0\x0cobj\n" + action + b"endobj\n") in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    assert _stream_hides(b"5\x000\x00obj\n" + action + b"endobj\n") in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    assert _stream_hides(b"5 0%pad\nobj\n" + action + b"endobj\n") in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    assert _stream_hides(b"5 0 obj\n" + action, b"BT (Hi) Tj ET\n") in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    assert _stream_hides(b"+5 +0 obj\n" + action, b"BT (Hi) Tj ET\n") in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    # qpdf versions reject this malformed record at different stages.
    # Both codes deny import; success or an unavailable parser must fail.
    assert _stream_hides(b"5+0 obj\n" + action, b"BT (Hi) Tj ET\n") in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    assert _stream_hides(b"5-0 obj\n" + action, b"BT (Hi) Tj ET\n") in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    assert _stream_hides(b"+5+0 obj\n" + action, b"BT (Hi) Tj ET\n") in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    assert _stream_hides_without_length(b"+5 +0 obj\n" + action) in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    assert _stream_hides_without_length(b"5+0 obj\n" + action) in {"PDF_INVALID", "PDF_ACTIVE_CONTENT"}
    # The same xref trick is ambiguous even without a script. A real content
    # stream that merely draws those letters is accepted below.
    assert _stream_hides(b"q 5 0 obj\nBT (Hi) Tj ET\n") == "PDF_INVALID"
    assert _stream_hides(b"/Span << /Lang (ru) >> BDC\n") == "PDF_INVALID"


def test_drawing_commands_are_not_actions():
    assert _reject_pdf(_plain(contents=b"q 5 0 obj\nBT (Hi) Tj ET\n"))[1] == ""
    assert _reject_pdf(_plain(contents=b"/Span << /Lang (ru) >> BDC\n"))[1] == ""


def test_missing_qpdf_fails_closed():
    previous = os.environ.get("QPDF_BIN")
    os.environ["QPDF_BIN"] = "/nonexistent/qpdf"
    try:
        assert _reject_pdf(_plain())[1] == "PDF_SANITIZATION_FAILED"
    finally:
        if previous is None:
            os.environ.pop("QPDF_BIN", None)
        else:
            os.environ["QPDF_BIN"] = previous


def test_google_docs_analog_is_passive():
    path = Path("/tmp/gdocs-anon-a4.pdf")
    if not path.is_file():
        message, code, pages = _reject_pdf(_plain())
        assert message is None and code == "" and pages == 1
        return
    blob = path.read_bytes()
    report = inspect_pdf(blob)
    assert report.dangerous == [] and report.encrypted is False and report.pages >= 1
    assert "/aa" in legacy_byte_hits(blob)
    message, code, pages = _reject_pdf(blob)
    assert message is None and code == "" and pages >= 1


def test_studio_preview_rasters_only_an_accepted_pdf():
    import tempfile
    from studio.web import _pdf_page
    script = _plain(b"<< /Type /Catalog /Pages 2 0 R /OpenAction << /S /JavaScript /JS (alert) >> >>")
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        blocked = root / "blocked.png"
        assert _pdf_page(_write(root / "bad.pdf", script), blocked) is False
        assert blocked.is_file() is False
        opened = root / "ok.png"
        assert _pdf_page(_write(root / "ok.pdf", _plain()), opened) is True
        assert opened.is_file() and opened.stat().st_size > 0


def _write(path: Path, blob: bytes) -> Path:
    path.write_bytes(blob)
    return path


if __name__ == "__main__":
    for fn in (
        test_font_subset_is_not_an_action,
        test_exact_javascript_is_rejected,
        test_qpdf_stdout_cap_rejects_before_parse,
        test_javascript_inside_a_content_stream_is_text,
        test_javascript_inside_object_stream_is_rejected,
        test_uri_and_openaction_without_script_pass,
        test_encrypt_launch_and_limits,
        test_real_encryption_is_rejected,
        test_hex_escaped_actions_are_rejected,
        test_long_and_escaped_object_streams_are_scanned,
        test_indirect_object_stream_and_predictor_are_closed,
        test_conflicting_length_cannot_hide_an_action,
        test_object_hidden_in_a_stream_is_rejected,
        test_drawing_commands_are_not_actions,
        test_missing_qpdf_fails_closed,
        test_google_docs_analog_is_passive,
        test_studio_preview_rasters_only_an_accepted_pdf,
    ):
        print(fn.__name__)
        fn()
        print("ok", fn.__name__)
