"""Structural PDF names. A font subset must not look like an action."""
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


def test_font_subset_is_not_an_action():
    blob = _page(b"4 0 obj\n<< /Type /FontDescriptor /FontName /AAAAAA+ArialMT >>\nendobj\n")
    report = inspect_pdf(blob)
    assert "/AAAAAA+ArialMT" in report.names
    assert "/AA" not in report.names
    assert report.dangerous == []
    assert "/aa" in legacy_byte_hits(blob)
    message, code, pages = _reject_pdf(blob)
    assert message is None and code == "" and pages == 1


def test_exact_javascript_is_rejected():
    blob = _page(b"4 0 obj\n<< /S /JavaScript /JS (alert) /AA << /O 4 0 R >> >>\nendobj\n")
    message, code, _pages = _reject_pdf(blob)
    assert code == "PDF_ACTIVE_CONTENT"
    assert "активное" in message


def test_javascript_inside_a_content_stream_is_text():
    payload = b"(the letters /JavaScript are drawn)"
    stream = b"4 0 obj\n<< /Length %d >>\nstream\n%s\nendstream\nendobj\n" % (len(payload), payload)
    message, code, pages = _reject_pdf(_page(stream))
    assert message is None and code == "" and pages == 1


def test_javascript_inside_object_stream_is_rejected():
    inner = b"<< /S /JavaScript /JS (alert) >>"
    compressed = zlib.compress(inner)
    stream = (
        b"4 0 obj\n<< /Type /ObjStm /N 1 /First 8 /Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream\nendobj\n"
        % (len(compressed), compressed)
    )
    message, code, _pages = _reject_pdf(_page(stream))
    assert code == "PDF_ACTIVE_CONTENT"


def test_uri_and_openaction_without_script_pass():
    blob = _page(b"4 0 obj\n<< /Type /Action /S /URI /URI (https://example.com) /OpenAction 4 0 R >>\nendobj\n")
    message, code, _pages = _reject_pdf(blob)
    assert message is None and code == ""


def test_encrypt_launch_and_limits():
    encrypted = _page(trailer=b"<< /Root 1 0 R /Encrypt 9 0 R >>")
    message, code, _pages = _reject_pdf(encrypted)
    assert code == "PDF_ENCRYPTED"
    launch = _page(b"4 0 obj\n<< /S /Launch /F (calc) >>\nendobj\n")
    assert _reject_pdf(launch)[1] == "PDF_ACTIVE_CONTENT"
    huge = b"%PDF-" + b"0" * (8 * 1024 * 1024)
    assert _reject_pdf(huge)[1] == "PDF_SIZE_LIMIT"
    many = b"%PDF-1.4\n" + b"".join(b"<< /Type /Page >>\n" for _ in range(21))
    assert _reject_pdf(many)[1] == "PDF_PAGE_LIMIT"
    assert _reject_pdf(b"%PDF-1.4\nstream\n")[1] == "PDF_INVALID"


def test_hex_escaped_actions_are_rejected():
    escaped = _page(b"4 0 obj\n<< /S /#4AavaScript /#4AS (alert) /OpenAction 4 0 R >>\nendobj\n")
    assert _reject_pdf(escaped)[1] == "PDF_ACTIVE_CONTENT"
    encrypted = _page(trailer=b"<< /Root 1 0 R /#45ncrypt 9 0 R >>")
    assert _reject_pdf(encrypted)[1] == "PDF_ENCRYPTED"
    lower = _page(b"4 0 obj\n<< /S /javascript >>\nendobj\n")
    assert _reject_pdf(lower)[1] == "PDF_ACTIVE_CONTENT"


def test_long_and_escaped_object_streams_are_scanned():
    inner = b"<< /S /JavaScript /JS (alert) >>"
    compressed = zlib.compress(inner)
    pad = b"/Pad (" + (b"A" * 2000) + b") "
    long = (
        b"4 0 obj\n<< /Type /ObjStm /N 1 /First 8 " + pad
        + b"/Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream\nendobj\n" % (len(compressed), compressed)
    )
    assert _reject_pdf(_page(long))[1] == "PDF_ACTIVE_CONTENT"
    escaped = (
        b"4 0 obj\n<< /Type /ObjStm /N 1 /First 8 /Length %d /Filter /Fl#61teDecode >>\nstream\n%s\nendstream\nendobj\n"
        % (len(compressed), compressed)
    )
    assert _reject_pdf(_page(escaped))[1] == "PDF_ACTIVE_CONTENT"
    hexed = inner.hex().encode() + b">"
    asciihex = (
        b"4 0 obj\n<< /Type /ObjStm /N 1 /First 8 /Length %d /Filter /ASCIIHexDecode >>\nstream\n%s\nendstream\nendobj\n"
        % (len(hexed), hexed)
    )
    assert _reject_pdf(_page(asciihex))[1] == "PDF_ACTIVE_CONTENT"


def test_indirect_object_stream_and_predictor_are_closed():
    inner = b"6 0 << /S /JavaScript /JS (alert) >>"
    compressed = zlib.compress(inner)
    indirect = (
        b"9 0 obj\n/ObjStm\nendobj\n"
        b"4 0 obj\n<< /Type 9 0 R /N 1 /First 4 /Filter /FlateDecode /Length %d >>\nstream\n%s\nendstream\nendobj\n"
        % (len(compressed), compressed)
    )
    assert _reject_pdf(_page(indirect))[1] == "PDF_ACTIVE_CONTENT"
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
    assert _reject_pdf(_page(clash))[1] == "PDF_INVALID"
    hidden = (
        b"4 0 obj\n<< /Length 4000 >>\nstream\n%s\nendstream\nendobj\n"
        b"5 0 obj\n<< /S /JavaScript /JS (alert) >>\nendobj\n" % payload
    )
    assert _reject_pdf(_page(hidden))[1] == "PDF_INVALID"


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
    assert _stream_hides(b"5 0 obj\n" + action + b"endstream\n" + gap + b"endobj\n", b"BT (Hi) Tj ET\n") == "PDF_INVALID"
    assert _stream_hides(b"5 0 obj\n" + action + b"endobj\n", b"BT (Hi) Tj ET\n") == "PDF_INVALID"
    assert _stream_hides(b"q 5 0 obj\n" + action + b"endobj\n") == "PDF_INVALID"
    assert _stream_hides(b"5\x0c0\x0cobj\n" + action + b"endobj\n") == "PDF_INVALID"
    assert _stream_hides(b"5\x000\x00obj\n" + action + b"endobj\n") == "PDF_INVALID"
    assert _stream_hides(b"5 0%pad\nobj\n" + action + b"endobj\n") == "PDF_INVALID"
    assert _stream_hides(b"5 0 obj\n" + action, b"BT (Hi) Tj ET\n") == "PDF_INVALID"
    assert _stream_hides(b"+5 +0 obj\n" + action, b"BT (Hi) Tj ET\n") == "PDF_INVALID"
    assert _stream_hides(b"5+0 obj\n" + action, b"BT (Hi) Tj ET\n") == "PDF_INVALID"
    assert _stream_hides(b"5-0 obj\n" + action, b"BT (Hi) Tj ET\n") == "PDF_INVALID"
    assert _stream_hides(b"+5+0 obj\n" + action, b"BT (Hi) Tj ET\n") == "PDF_INVALID"
    assert _stream_hides_without_length(b"+5 +0 obj\n" + action) == "PDF_INVALID"
    assert _stream_hides_without_length(b"5+0 obj\n" + action) == "PDF_INVALID"
    assert _stream_hides(b"q 5 0 obj\nBT (Hi) Tj ET\n") == ""
    assert _stream_hides(b"/Span << /Lang (ru) >> BDC\n") == ""



if __name__ == "__main__":
    for fn in (
        test_font_subset_is_not_an_action,
        test_exact_javascript_is_rejected,
        test_javascript_inside_a_content_stream_is_text,
        test_javascript_inside_object_stream_is_rejected,
        test_uri_and_openaction_without_script_pass,
        test_encrypt_launch_and_limits,
        test_hex_escaped_actions_are_rejected,
        test_long_and_escaped_object_streams_are_scanned,
        test_indirect_object_stream_and_predictor_are_closed,
        test_conflicting_length_cannot_hide_an_action,
        test_object_hidden_in_a_stream_is_rejected,
    ):
        print(fn.__name__)
        fn()
        print("ok", fn.__name__)
