"""Safe document conversion for bytes the caller already holds.

PDF bytes are returned unchanged for a later qpdf gate. This module does not
run qpdf. Text, Markdown, and simple HTML become plain paragraphs. Script,
style, and event-handler attributes are dropped. Office bytes are never
opened: if ``soffice`` is missing the result is CONVERSION_UNAVAILABLE;
if it is present the isolated command is returned and not executed.

No path is opened, no URL is fetched, no macro is run, and no process is spawned.
"""

from __future__ import annotations

import re
import shutil
import struct
from html.parser import HTMLParser
from typing import Callable

MAX_INPUT_BYTES = 8 * 1024 * 1024
MAX_IMAGE_EDGE = 8000
MAX_IMAGE_PIXELS = 24_000_000

ISOLATED_USER = "soffice-convert"
ISOLATED_PROFILE = "/var/lib/integra-convert/profile"
ISOLATED_IN = "/var/lib/integra-convert/in"
ISOLATED_OUT = "/var/lib/integra-convert/out"

PROFILE_NOTE = (
    "Seed registrymodifications.xcu under the isolated UserInstallation "
    "before conversion. Do not run soffice on the host network. "
    "The product path uses unshare --user --net. The systemd-run argv sets "
    "PrivateNetwork=yes. Do not drop either control."
)

# Read by LibreOffice from the isolated profile. Not fetched. Level 3 is
# "very high": unsigned macros do not run, and no trusted location is set.
MACRO_LOCKDOWN_XCU = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema">
 <item oor:path="/org.openoffice.Office.Common/Security/Scripting">
  <prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>
  <prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop>
  <prop oor:name="SecureURL" oor:op="fuse"><value></value></prop>
 </item>
</oor:items>
"""

_OFFICE_SUFFIX = {
    "docx": ".docx",
    "xlsx": ".xlsx",
    "pptx": ".pptx",
    "odt": ".odt",
    "ods": ".ods",
}
_EXT = {
    ".pdf": "pdf",
    ".png": "png",
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".tif": "tiff",
    ".tiff": "tiff",
    ".txt": "text",
    ".md": "markdown",
    ".markdown": "markdown",
    ".html": "html",
    ".htm": "html",
    ".docx": "docx",
    ".xlsx": "xlsx",
    ".pptx": "pptx",
    ".odt": "odt",
    ".ods": "ods",
}
_MEDIA = {
    "application/pdf": "pdf",
    "image/png": "png",
    "image/jpeg": "jpeg",
    "image/jpg": "jpeg",
    "image/tiff": "tiff",
    "image/tif": "tiff",
    "text/plain": "text",
    "text/markdown": "markdown",
    "text/x-markdown": "markdown",
    "text/html": "html",
    "application/xhtml+xml": "html",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "application/vnd.oasis.opendocument.text": "odt",
    "application/vnd.oasis.opendocument.spreadsheet": "ods",
}
_IMAGE_MEDIA = {
    "png": "image/png",
    "jpeg": "image/jpeg",
    "tiff": "image/tiff",
}
_SKIP_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "template",
        "iframe",
        "object",
        "embed",
        "applet",
        "link",
        "meta",
        "base",
        "svg",
        "math",
    }
)
_BLOCK_TAGS = frozenset(
    {
        "p",
        "div",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "li",
        "tr",
        "table",
        "thead",
        "tbody",
        "blockquote",
        "pre",
        "section",
        "article",
        "header",
        "footer",
        "ul",
        "ol",
        "figcaption",
        "dt",
        "dd",
        "caption",
        "address",
    }
)
_SOF = frozenset(
    {
        0xC0,
        0xC1,
        0xC2,
        0xC3,
        0xC5,
        0xC6,
        0xC7,
        0xC9,
        0xCA,
        0xCB,
        0xCD,
        0xCE,
        0xCF,
    }
)
_FENCE = re.compile(r"```[^\n]*\n.*?```", re.DOTALL)
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_TOKEN = re.compile("\ue000(\\d+)\ue001")
_MD_IMAGE = re.compile(r"!\[([^\[\]]*)\]\(([^)]*)\)")
_MD_LINK = re.compile(r"\[([^\[\]]*)\]\(([^)]*)\)")
_MD_REF = re.compile(r"\[([^\[\]]+)\]\[[^\]]*\]")
_ACTIVE = re.compile(r"(?is)<\s*(script|style)\b|\son[a-z]+\s*=")
_LEAF = re.compile(r"[^A-Za-z0-9._-]+")


def isolated_soffice_argv(source_basename: str) -> list[str]:
    """Argv for one isolated conversion. Does not run soffice.

    Separate user, no network, no macros. ``source_basename`` is sanitized to
    a single path segment and is not a URL. The profile named by
    ``-env:UserInstallation`` must already contain ``MACRO_LOCKDOWN_XCU``.
    """
    leaf = _safe_leaf(source_basename, "")
    return [
        "systemd-run",
        "--quiet",
        "--pipe",
        "--wait",
        "--collect",
        "--uid=soffice-convert",
        "--gid=soffice-convert",
        "--working-directory=/var/lib/integra-convert/in",
        "--property=PrivateNetwork=yes",
        "--property=NoNewPrivileges=yes",
        "--property=ProtectSystem=strict",
        "--property=ProtectHome=yes",
        "--property=PrivateTmp=yes",
        "--property=RestrictAddressFamilies=none",
        "--property=MemoryMax=512M",
        "--property=TasksMax=64",
        "--property=ReadWritePaths=/var/lib/integra-convert/out /var/lib/integra-convert/profile",
        "--setenv=SAL_DISABLE_CUPS=1",
        "--setenv=SAL_NO_NATIVE_FILE_DIALOGS=1",
        "--setenv=SAL_DISABLE_OPENCL=1",
        "--",
        "soffice",
        "--headless",
        "--norestore",
        "--nolockcheck",
        "--nologo",
        "--nofirststartwizard",
        "--nodefault",
        "--nocrashreport",
        "--convert-to",
        "pdf",
        "--outdir",
        "/var/lib/integra-convert/out",
        "-env:UserInstallation=file:///var/lib/integra-convert/profile",
        leaf,
    ]


def convert(
    data: bytes | bytearray,
    *,
    filename: str | None = None,
    media_type: str | None = None,
    soffice_lookup: Callable[[str], str | None] | None = None,
) -> dict:
    """Convert caller-held bytes or return an error dict. Never spawns a process."""
    if isinstance(data, str) or hasattr(data, "__fspath__"):
        return _fail("INVALID_INPUT", "Bytes are required. Paths and URLs are not opened.")
    if not isinstance(data, (bytes, bytearray)):
        return _fail("INVALID_INPUT", "Bytes are required. Paths and URLs are not opened.")

    blob = bytes(data)
    if len(blob) == 0:
        return _fail("EMPTY_INPUT", "Input is empty.")
    if len(blob) > MAX_INPUT_BYTES:
        return _fail("INPUT_TOO_LARGE", "Input exceeds 8 MiB.")

    hint = _hint(filename, media_type)
    if hint == "conflict":
        return _fail("CONFLICTING_TYPE", "Filename and media type do not agree.")

    magic = _magic(blob)
    if magic in ("pdf", "png", "jpeg", "tiff"):
        kind = magic
    elif hint in ("png", "jpeg", "tiff"):
        return _fail("INVALID_IMAGE", "Image magic bytes do not match the declared type.")
    elif hint == "pdf":
        return _fail("INVALID_PDF", "PDF magic is missing. Bytes were not rewritten.")
    else:
        kind = hint

    if kind == "pdf":
        return _ok(
            kind="pdf",
            media_type="application/pdf",
            data=blob,
            passthrough=True,
            qpdf="deferred",
        )
    if kind in ("png", "jpeg", "tiff"):
        return _image(blob, kind)
    if kind in _OFFICE_SUFFIX:
        return _office(blob, kind, filename, soffice_lookup)
    if kind in ("text", "markdown", "html"):
        return _text(blob, kind)
    return _fail("UNSUPPORTED_FORMAT", "Format is not accepted.")


def _ok(**fields: object) -> dict:
    result = {
        "ok": True,
        "executed": False,
        "fetches_urls": False,
        "executes_macros": False,
        "spawns_process": False,
    }
    result.update(fields)
    return result


def _fail(code: str, message: str, **fields: object) -> dict:
    result = {
        "ok": False,
        "code": code,
        "error": message,
        "executed": False,
        "fetches_urls": False,
        "executes_macros": False,
        "spawns_process": False,
    }
    result.update(fields)
    return result


def _magic(blob: bytes) -> str | None:
    if blob.startswith(b"%PDF-"):
        return "pdf"
    if blob.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if blob.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if blob.startswith(b"II*\x00") or blob.startswith(b"MM\x00*"):
        return "tiff"
    return None


def _hint(filename: object, media_type: object) -> str | None:
    ext_kind = _EXT.get(_suffix(filename) or "")
    media_kind = None
    if isinstance(media_type, str):
        base = media_type.split(";", 1)[0].strip().lower()
        media_kind = _MEDIA.get(base)
    if ext_kind and media_kind and ext_kind != media_kind:
        return "conflict"
    return ext_kind or media_kind


def _suffix(filename: object) -> str | None:
    if not isinstance(filename, str) or not filename:
        return None
    if any(ch in filename for ch in "\r\n\x00"):
        return None
    leaf = filename.replace("\\", "/").rsplit("/", 1)[-1]
    if leaf in ("", ".", ".."):
        return None
    dot = leaf.rfind(".")
    if dot <= 0:
        return None
    ext = leaf[dot:].lower()
    if len(ext) > 16:
        return None
    return ext


def _image(blob: bytes, kind: str) -> dict:
    if kind == "png":
        size = _png_size(blob)
    elif kind == "jpeg":
        size = _jpeg_size(blob)
    else:
        size = _tiff_size(blob)
    if isinstance(size, dict):
        return size
    width, height = size
    checked = _check_dimensions(width, height)
    if checked is not None:
        return checked
    return _ok(
        kind="image",
        source_kind=kind,
        media_type=_IMAGE_MEDIA[kind],
        width=width,
        height=height,
        data=blob,
    )


def _check_dimensions(width: int, height: int) -> dict | None:
    if width <= 0 or height <= 0:
        return _fail("INVALID_IMAGE", "Image dimensions are not positive.")
    if (
        width > MAX_IMAGE_EDGE
        or height > MAX_IMAGE_EDGE
        or width * height > MAX_IMAGE_PIXELS
    ):
        return _fail(
            "IMAGE_TOO_LARGE",
            "Image exceeds 8000 px on a side or 24 megapixels.",
        )
    return None


def _png_size(blob: bytes) -> tuple[int, int] | dict:
    if len(blob) < 24 or blob[12:16] != b"IHDR":
        return _fail("INVALID_IMAGE", "PNG IHDR is missing.")
    length = struct.unpack_from(">I", blob, 8)[0]
    if length < 8:
        return _fail("INVALID_IMAGE", "PNG IHDR is truncated.")
    width, height = struct.unpack_from(">II", blob, 16)
    return width, height


def _jpeg_size(blob: bytes) -> tuple[int, int] | dict:
    index = 2
    seen = 0
    limit = len(blob)
    while index < limit and seen < 4096:
        if blob[index] != 0xFF:
            return _fail("INVALID_IMAGE", "JPEG marker sync lost.")
        while index < limit and blob[index] == 0xFF:
            index += 1
        if index >= limit:
            break
        marker = blob[index]
        index += 1
        seen += 1
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            continue
        if marker in (0xD9, 0xDA):
            break
        if index + 2 > limit:
            return _fail("INVALID_IMAGE", "JPEG segment is truncated.")
        seglen = struct.unpack_from(">H", blob, index)[0]
        if seglen < 2 or index + seglen > limit:
            return _fail("INVALID_IMAGE", "JPEG segment length is invalid.")
        if marker in _SOF:
            if seglen < 7:
                return _fail("INVALID_IMAGE", "JPEG SOF is truncated.")
            height, width = struct.unpack_from(">HH", blob, index + 3)
            return width, height
        index += seglen
    return _fail("INVALID_IMAGE", "JPEG dimensions are missing.")


def _tiff_size(blob: bytes) -> tuple[int, int] | dict:
    if len(blob) < 8:
        return _fail("INVALID_IMAGE", "TIFF header is truncated.")
    if blob[:2] == b"II":
        endian = "<"
    elif blob[:2] == b"MM":
        endian = ">"
    else:
        return _fail("INVALID_IMAGE", "TIFF byte order is missing.")
    magic = struct.unpack_from(endian + "H", blob, 2)[0]
    if magic != 42:
        return _fail("INVALID_IMAGE", "Only classic TIFF is accepted.")
    offset = struct.unpack_from(endian + "I", blob, 4)[0]
    seen: set[int] = set()
    for _ in range(8):
        if offset in seen or offset < 8 or offset + 2 > len(blob):
            break
        seen.add(offset)
        count = struct.unpack_from(endian + "H", blob, offset)[0]
        if count > 64 or offset + 2 + count * 12 > len(blob):
            return _fail("INVALID_IMAGE", "TIFF IFD is invalid.")
        width = None
        height = None
        for entry in range(count):
            pos = offset + 2 + entry * 12
            tag, typ, nvals = struct.unpack_from(endian + "HHI", blob, pos)
            if tag not in (256, 257) or nvals != 1 or typ not in (3, 4):
                continue
            if typ == 3:
                value = struct.unpack_from(endian + "H", blob, pos + 8)[0]
            else:
                value = struct.unpack_from(endian + "I", blob, pos + 8)[0]
            if tag == 256:
                width = value
            else:
                height = value
        if width is not None and height is not None:
            return width, height
        next_at = offset + 2 + count * 12
        if next_at + 4 > len(blob):
            break
        offset = struct.unpack_from(endian + "I", blob, next_at)[0]
        if offset == 0:
            break
    return _fail("INVALID_IMAGE", "TIFF dimensions are missing.")


def _office(
    blob: bytes,
    kind: str,
    filename: object,
    soffice_lookup: Callable[[str], str | None] | None,
) -> dict:
    if not blob.startswith(b"PK\x03\x04"):
        return _fail("INVALID_OFFICE", "Office bytes are not a zip container.")
    suffix = _OFFICE_SUFFIX[kind]
    leaf = _safe_leaf(filename if isinstance(filename, str) else suffix, suffix)
    command = isolated_soffice_argv(leaf)
    lookup = soffice_lookup if soffice_lookup is not None else shutil.which
    found = lookup("soffice")
    present = isinstance(found, str) and found != ""
    fields = {
        "command": command,
        "profile_xcu": MACRO_LOCKDOWN_XCU,
        "profile_note": PROFILE_NOTE,
        "source_kind": kind,
        "soffice_present": present,
        "isolated_user": ISOLATED_USER,
    }
    if not present:
        return _fail(
            "CONVERSION_UNAVAILABLE",
            "LibreOffice soffice is missing. Office bytes were not converted or executed.",
            **fields,
        )
    return _fail(
        "ISOLATED_CONVERSION_REQUIRED",
        "soffice is present but was not executed. Use the isolated command only: "
        "user soffice-convert, no network, macros disabled.",
        **fields,
    )


def _safe_leaf(name: object, suffix: str) -> str:
    raw = "document"
    if isinstance(name, str) and name:
        raw = name.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = _LEAF.sub("_", raw).strip(" ")
    while cleaned.startswith("."):
        cleaned = cleaned[1:]
    cleaned = cleaned[:80]
    if not cleaned:
        cleaned = "document"
    if suffix and not cleaned.lower().endswith(suffix):
        cleaned = cleaned[: 80 - len(suffix)] + suffix
    if "/" in cleaned or cleaned.startswith(".") or cleaned in {".", ".."}:
        return "document" + suffix if suffix else "document"
    return cleaned


def _text(blob: bytes, kind: str) -> dict:
    if b"\x00" in blob:
        return _fail("INVALID_TEXT", "NUL bytes are not accepted in text.")
    try:
        raw = blob.decode("utf-8-sig")
    except UnicodeDecodeError:
        return _fail("TEXT_ENCODING", "Text must be UTF-8.")
    active = _ACTIVE.search(raw) is not None
    if kind == "html":
        plain = _html_to_text(raw)
    elif kind == "markdown":
        masked, slots = _mask_code(raw)
        plain = _restore(_html_to_text(masked), slots)
        plain = _markdown_to_text(plain)
    else:
        plain = raw
    paragraphs = _paragraphs(plain)
    return _ok(
        kind="text",
        source_kind=kind,
        media_type="text/plain",
        paragraphs=paragraphs,
        text="\n\n".join(paragraphs),
        markup=False,
        active_content_removed=active and kind in ("html", "markdown"),
    )


def _paragraphs(text: str) -> list[str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n[ \t]*\n+", normalized)
    paragraphs = []
    for block in blocks:
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in block.split("\n")]
        joined = " ".join(line for line in lines if line)
        if joined:
            paragraphs.append(joined)
    return paragraphs


def _html_to_text(text: str) -> str:
    parser = _TextExtractor()
    parser.feed(text)
    parser.close()
    return parser.text()


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, _attrs: list) -> None:
        self._start(tag)

    def handle_startendtag(self, tag: str, _attrs: list) -> None:
        self._start(tag, empty=True)

    def _start(self, tag: str, empty: bool = False) -> None:
        name = tag.lower()
        if self._skip:
            if name in _SKIP_TAGS and not empty:
                self._skip += 1
            return
        if name in _SKIP_TAGS:
            if not empty:
                self._skip += 1
            return
        if name == "br":
            self._chunks.append("\n")
            return
        if name in ("td", "th"):
            self._chunks.append(" ")
            return
        if name in _BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        if name in _SKIP_TAGS and self._skip:
            self._skip -= 1
            return
        if self._skip:
            return
        if name in _BLOCK_TAGS:
            self._chunks.append("\n\n")

    def handle_data(self, data: str) -> None:
        if self._skip or not data:
            return
        self._chunks.append(data)

    def handle_comment(self, _data: str) -> None:
        return

    def text(self) -> str:
        return "".join(self._chunks)


def _mask_code(text: str) -> tuple[str, list[str]]:
    slots: list[str] = []

    def take(pattern: re.Pattern[str], blob: str) -> str:
        def repl(match: re.Match[str]) -> str:
            slots.append(match.group(0))
            return f"\ue000{len(slots) - 1}\ue001"

        return pattern.sub(repl, blob)

    masked = take(_FENCE, text)
    masked = take(_INLINE_CODE, masked)
    return masked, slots


def _restore(text: str, slots: list[str]) -> str:
    def repl(match: re.Match[str]) -> str:
        index = int(match.group(1))
        if index < 0 or index >= len(slots):
            return ""
        return _unwrap_code(slots[index])

    return _TOKEN.sub(repl, text)


def _unwrap_code(raw: str) -> str:
    if raw.startswith("```"):
        body = re.sub(r"^```[^\n]*\n", "", raw)
        return re.sub(r"\n?```$", "", body)
    if len(raw) >= 2 and raw.startswith("`") and raw.endswith("`"):
        return raw[1:-1]
    return raw


def _markdown_to_text(text: str) -> str:
    text = _MD_IMAGE.sub(lambda match: match.group(1), text)
    text = _MD_LINK.sub(lambda match: match.group(1), text)
    text = _MD_REF.sub(lambda match: match.group(1), text)
    lines = []
    for line in text.split("\n"):
        if re.match(r"^\s{0,3}\[[^\]]+\]:\s+\S+", line):
            continue
        if re.match(r"^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$", line):
            continue
        line = re.sub(r"^\s{0,3}#{1,6}\s+", "", line)
        line = re.sub(r"^\s{0,3}>\s?", "", line)
        line = re.sub(r"^\s{0,3}(?:[-*+]|\d+[.)])\s+", "", line)
        line = re.sub(r"(\*\*|__)(.+?)\1", r"\2", line)
        line = re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"\1", line)
        line = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"\1", line)
        lines.append(line)
    return "\n".join(lines)
