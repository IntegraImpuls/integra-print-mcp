"""PDF acceptance uses qpdf as the structural authority.

A file is printable only when qpdf exits 0, its parsed object graph has no
active-content names, and pdfinfo does not report JavaScript. Warnings,
xref reconstruction, and parser disagreement are refusals. The bytes stored
for printing are the qpdf rewrite, which can differ from the original.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

MAX_PDF_BYTES = 8 * 1024 * 1024
MAX_PAGES = 20
MAX_DECLARED_STREAM = 48 * 1024 * 1024
MAX_IMAGE_PIXELS = 24_000_000
MAX_IMAGE_SIDE = 8000
MAX_TOOL_OUTPUT = 16 * 1024 * 1024
MAX_TOOL_ERROR = 1024 * 1024

DANGEROUS = {
    "/js",
    "/javascript",
    "/launch",
    "/richmedia",
    "/richmediacontent",
    "/embeddedfile",
    "/embeddedfiles",
    "/xfa",
    "/submitform",
    "/importdata",
    "/gotor",
    "/gotoe",
    "/movie",
    "/rendition",
    "/setocgstate",
    "/aa",
    "/richmediaexecute",
    "/sound",
    "/fileattachment",
    "/ef",
}
SCRIPT_SCHEMES = ("javascript:", "vbscript:", "file:", "ms-its:", "mk-its:", "data:")


class PdfGateError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class PdfDecision:
    code: str
    message: str
    pages: int
    print_bytes: bytes | None


def decide(blob: bytes) -> PdfDecision:
    try:
        pages, printed = _accept(blob)
    except PdfGateError as exc:
        return PdfDecision(exc.code, exc.message, 0, None)
    return PdfDecision("", "", pages, printed)


def _accept(blob: bytes) -> tuple[int, bytes]:
    if not isinstance(blob, (bytes, bytearray)):
        raise PdfGateError("PDF_INVALID", "Файл не является PDF.")
    blob = bytes(blob)
    if len(blob) > MAX_PDF_BYTES:
        raise PdfGateError("PDF_SIZE_LIMIT", "PDF больше 8 МБ.")
    if not blob.startswith(b"%PDF-"):
        raise PdfGateError("PDF_INVALID", "Файл не является PDF.")
    qpdf = _tool("QPDF_BIN", "qpdf")
    pdfinfo = _tool("PDFINFO_BIN", "pdfinfo")
    if not qpdf or not pdfinfo:
        raise PdfGateError(
            "PDF_SANITIZATION_FAILED",
            "Проверка PDF недоступна: нужны qpdf и pdfinfo. Файл не принят.",
        )
    with tempfile.TemporaryDirectory(prefix="pdfgate-") as raw:
        root = Path(raw)
        os.chmod(root, 0o700)
        source = root / "in.pdf"
        _write_private(source, blob)
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "LANG": "C",
            "LC_ALL": "C",
            "TMPDIR": str(root),
        }
        checked = _run([qpdf, "--check", str(source)], root, env, 20)
        info = _run([pdfinfo, str(source)], root, env, 15)
        listed = _run([qpdf, "--json", "--json-stream-data=none", str(source)], root, env, 20)
        graph = _load_json(listed[1] if listed else b"")
        if _needs_password(checked, info, listed) or _encrypted(graph, info[1] if info else b"", info[2] if info else b""):
            raise PdfGateError("PDF_ENCRYPTED", "Зашифрованный PDF не принимается.")
        if _dangerous(graph) or _javascript(info[1] if info else b"", info[2] if info else b""):
            raise PdfGateError("PDF_ACTIVE_CONTENT", "PDF содержит запрещённое активное содержимое.")
        if _attachments(graph):
            raise PdfGateError("PDF_ACTIVE_CONTENT", "PDF содержит вложенные файлы.")
        if checked is None or info is None or listed is None:
            raise PdfGateError("PDF_RENDER_TIMEOUT", "Разбор PDF превысил время.")
        if checked[0] != 0 or listed[0] != 0 or info[0] != 0 or graph is None:
            raise PdfGateError("PDF_INVALID", "Структура PDF неоднозначна или повреждена.")
        pages = _pages(graph)
        if pages < 1:
            raise PdfGateError("PDF_INVALID", "В PDF нет страниц.")
        if pages > MAX_PAGES:
            raise PdfGateError("PDF_PAGE_LIMIT", "В PDF больше 20 страниц.")
        reported = _pdfinfo_pages(info[1] if info and info[0] == 0 else b"")
        if reported is not None and reported != pages:
            raise PdfGateError("PDF_INVALID", "Число страниц PDF не подтверждено.")
        _images(graph)
        _stream_budget(graph)
        target = root / "out.pdf"
        rebuilt = _run(
            [
                qpdf,
                "--deterministic-id",
                "--object-streams=disable",
                "--newline-before-endstream",
                str(source),
                str(target),
            ],
            root,
            env,
            20,
        )
        if rebuilt is None:
            raise PdfGateError("PDF_RENDER_TIMEOUT", "Разбор PDF превысил время.")
        if rebuilt[0] != 0 or not target.is_file():
            raise PdfGateError("PDF_INVALID", "PDF нельзя однозначно пересобрать.")
        printed = target.read_bytes()
        if not printed.startswith(b"%PDF-") or len(printed) > MAX_PDF_BYTES:
            raise PdfGateError("PDF_SANITIZATION_FAILED", "Пересобранный PDF отклонён.")
        again = _run([qpdf, "--check", str(target)], root, env, 20)
        info2 = _run([pdfinfo, str(target)], root, env, 15)
        listed2 = _run([qpdf, "--json", "--json-stream-data=none", str(target)], root, env, 20)
        graph2 = _load_json(listed2[1] if listed2 else b"")
        if again is None or info2 is None or listed2 is None:
            raise PdfGateError("PDF_RENDER_TIMEOUT", "Разбор PDF превысил время.")
        if _encrypted(graph2, info2[1], info2[2]) or _dangerous(graph2) or _javascript(info2[1], info2[2]) or _attachments(graph2):
            raise PdfGateError("PDF_ACTIVE_CONTENT", "Пересобранный PDF содержит запрещённое содержимое.")
        if again[0] != 0 or info2[0] != 0 or listed2[0] != 0 or _pages(graph2) != pages:
            raise PdfGateError("PDF_INVALID", "Пересобранный PDF не прошёл повторную проверку.")
        return pages, printed


def _tool(env_name: str, program: str) -> str:
    override = os.environ.get(env_name, "").strip()
    if override:
        path = Path(override)
        return str(path) if path.is_file() and os.access(path, os.X_OK) else ""
    return shutil.which(program) or ""


def _write_private(path: Path, blob: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, blob)
    finally:
        os.close(fd)


def render_preview(argv: list[str], timeout: int) -> None:
    """Bound Linux Poppler workers independently of the web and MCP processes."""
    if sys.platform.startswith("linux"):
        limiter = shutil.which("prlimit")
        if not limiter:
            raise OSError("PDF preview requires util-linux prlimit")
        argv = [limiter, "--as=838860800", "--cpu=25", "--fsize=83886080",
                "--core=0", "--", *argv]
    subprocess.run(argv, check=True, timeout=timeout, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _limits() -> None:
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (15, 15))
    resource.setrlimit(resource.RLIMIT_FSIZE, (20 * 1024 * 1024, 20 * 1024 * 1024))
    try:
        resource.setrlimit(resource.RLIMIT_AS, (800 * 1024 * 1024, 800 * 1024 * 1024))
    except (ValueError, OSError):
        return


def _run(argv: list[str], cwd: Path, env: dict[str, str], timeout: int):
    proc = subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        preexec_fn=_limits,
    )
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        return None
    out = out or b""
    err = err or b""
    if len(out) > MAX_TOOL_OUTPUT or len(err) > MAX_TOOL_ERROR:
        raise PdfGateError("PDF_SIZE_LIMIT", "Ответ разборщика PDF слишком большой.")
    return proc.returncode, out, err


def _load_json(raw: bytes):
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return None


def _line_value(blob: bytes, label: bytes) -> str:
    for line in blob.splitlines():
        if line.lower().startswith(label.lower() + b":"):
            return line.split(b":", 1)[1].decode("latin-1", "ignore").strip().casefold()
    return ""


def _needs_password(*results) -> bool:
    for item in results:
        if not item:
            continue
        text = (item[1] + b"\n" + item[2]).lower()
        if b"invalid password" in text or b"incorrect password" in text:
            return True
    return False


def _encrypted(graph, stdout: bytes, stderr: bytes) -> bool:
    if isinstance(graph, dict):
        encrypt = graph.get("encrypt")
        if isinstance(encrypt, dict) and encrypt.get("encrypted") is True:
            return True
    text = stdout + b"\n" + stderr
    return _line_value(text, b"Encrypted") == "yes"


def _javascript(stdout: bytes, stderr: bytes) -> bool:
    return _line_value(stdout + b"\n" + stderr, b"JavaScript") == "yes"


def _attachments(graph) -> bool:
    if not isinstance(graph, dict):
        return False
    files = graph.get("attachments")
    return isinstance(files, dict) and bool(files)


def _strip_ignored(text: str) -> str:
    """Drop NULs, format marks, controls, and spaces that hide a URI scheme."""
    chars = []
    for char in text:
        if char == "\x00" or unicodedata.category(char) in {"Cf", "Cc", "Zs"}:
            continue
        chars.append(char)
    return "".join(chars)


def _pdf_string_views(value: str) -> list[str]:
    """qpdf JSON strings are u:unicode or b:hex. Return every reading we must test."""
    text = value.strip()
    prefix = text[:2].casefold()
    if prefix == "u:":
        return [text[2:]]
    if prefix != "b:":
        return [text]
    try:
        raw = bytes.fromhex(text[2:])
    except ValueError:
        return []
    views = [raw.decode("latin-1")]
    try:
        views.append(raw.decode("utf-8"))
    except UnicodeError:
        pass
    views.append(bytes(byte for byte in raw if 32 < byte < 127).decode("ascii"))
    return views


def _leading_scheme(folded: str) -> str:
    """Scheme token before the first colon, after a non-letter prefix."""
    index = 0
    size = len(folded)
    while index < size and not ("a" <= folded[index] <= "z"):
        index += 1
    start = index
    while index < size and (
        ("a" <= folded[index] <= "z") or folded[index].isdigit() or folded[index] in "+-."
    ):
        index += 1
    if index < size and folded[index] == ":":
        return folded[start : index + 1]
    return ""


def _scheme(value: str) -> str:
    """Refuse a script or file scheme even when PDFDocEncoding hides the prefix."""
    for view in _pdf_string_views(value):
        cleaned = _strip_ignored(view).casefold()
        collapsed = "".join(char for char in cleaned if char.isascii())
        for candidate in (cleaned, collapsed):
            token = _leading_scheme(candidate)
            if token in SCRIPT_SCHEMES:
                return token
    return ""


def _pdfinfo_pages(blob: bytes) -> int | None:
    raw = _line_value(blob, b"Pages")
    return int(raw) if raw.isdigit() else None


def _consider(value, found: set[str]) -> None:
    if not isinstance(value, str):
        return
    folded = value.casefold()
    if folded in DANGEROUS or _scheme(value):
        found.add(folded)


def _walk(node, found: set[str], depth: int) -> None:
    if depth > 40:
        raise PdfGateError("PDF_INVALID", "Структура PDF слишком глубокая.")
    if isinstance(node, dict):
        for key, value in node.items():
            _consider(key, found)
            _walk(value, found, depth + 1)
    elif isinstance(node, list):
        for item in node:
            _walk(item, found, depth + 1)
    else:
        _consider(node, found)


def _dangerous(graph) -> bool:
    if graph is None:
        return False
    found: set[str] = set()
    _walk(graph, found, 0)
    return bool(found)


def _pages(graph) -> int:
    pages = graph.get("pages") if isinstance(graph, dict) else None
    if not isinstance(pages, list):
        raise PdfGateError("PDF_INVALID", "Число страниц PDF не подтверждено.")
    return len(pages)


def _images(graph) -> None:
    for page in graph.get("pages") or []:
        if not isinstance(page, dict):
            continue
        for image in page.get("images") or []:
            if not isinstance(image, dict):
                continue
            width = image.get("width") or image.get("pixelwidth")
            height = image.get("height") or image.get("pixelheight")
            if not isinstance(width, int) or not isinstance(height, int):
                continue
            if width > MAX_IMAGE_SIDE or height > MAX_IMAGE_SIDE or width * height > MAX_IMAGE_PIXELS:
                raise PdfGateError("PDF_SIZE_LIMIT", "Изображение в PDF слишком большое.")


def _stream_budget(graph) -> None:
    total = 0

    def walk(node, depth: int) -> None:
        nonlocal total
        if depth > 40:
            return
        if isinstance(node, dict):
            length = node.get("/Length")
            if isinstance(length, int) and length > 0:
                total += length
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            for item in node:
                walk(item, depth + 1)

    walk(graph, 0)
    if total > MAX_DECLARED_STREAM:
        raise PdfGateError("PDF_SIZE_LIMIT", "Потоки PDF слишком большие.")
