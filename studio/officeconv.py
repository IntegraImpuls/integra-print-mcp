"""Run LibreOffice on bytes the caller already holds.

The converter writes a private profile that disables macros, then starts
``soffice`` with a stripped environment and a timeout. It does not fetch a
URL, open a caller path, or pass the document to a printer. If ``soffice``
is absent the result is ``CONVERSION_UNAVAILABLE`` and nothing is spawned.
"""
from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from studio.convert import MACRO_LOCKDOWN_XCU, _OFFICE_SUFFIX

TIMEOUT_SECONDS = 45
MAX_PDF_BYTES = 8 * 1024 * 1024
MAX_UNCOMPRESSED = 32 * 1024 * 1024


def execute_office(blob: bytes, kind: str, display_name: str = "") -> dict:
    del display_name
    suffix = _OFFICE_SUFFIX.get(kind)
    if suffix is None or not blob.startswith(b"PK\x03\x04"):
        return _fail("INVALID_OFFICE", "Office bytes are not a supported zip container.")
    if not _zip_is_bounded(blob):
        return _fail("INVALID_OFFICE", "Office archive is not a bounded zip. It was not opened.")
    soffice = shutil.which("soffice")
    if not soffice:
        return _fail("CONVERSION_UNAVAILABLE", "LibreOffice soffice is not installed.")
    leaf = "document" + suffix
    try:
        pdf = _run(soffice, blob, leaf)
    except subprocess.TimeoutExpired:
        return _fail("CONVERSION_TIMEOUT", "LibreOffice exceeded the time limit. Nothing was printed.")
    except OSError as exc:
        return _fail("CONVERSION_FAILED", "LibreOffice did not start: " + str(exc)[:160])
    if not pdf.startswith(b"%PDF-") or len(pdf) > MAX_PDF_BYTES:
        return _fail("CONVERSION_FAILED", "LibreOffice did not return a PDF inside the size limit.")
    return {
        "ok": True,
        "data": pdf,
        "media_type": "application/pdf",
        "executed": True,
        "executes_macros": False,
        "fetches_urls": False,
        "network_isolated": False,
    }


def _run(soffice: str, blob: bytes, leaf: str) -> bytes:
    with tempfile.TemporaryDirectory(prefix="integra-convert-") as raw:
        root = Path(raw)
        os.chmod(root, 0o700)
        incoming = root / "in"
        outgoing = root / "out"
        profile = root / "profile" / "user"
        incoming.mkdir(mode=0o700)
        outgoing.mkdir(mode=0o700)
        profile.mkdir(parents=True, mode=0o700)
        (profile / "registrymodifications.xcu").write_text(MACRO_LOCKDOWN_XCU, encoding="utf-8")
        source = incoming / leaf
        source.write_bytes(blob)
        os.chmod(source, 0o600)
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "HOME": str(root / "profile"),
            "TMPDIR": str(root),
            "SAL_DISABLE_CUPS": "1",
            "SAL_NO_NATIVE_FILE_DIALOGS": "1",
            "SAL_DISABLE_OPENCL": "1",
        }
        profile_uri = (root / "profile").as_uri()
        subprocess.run(
            [
                soffice,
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
                str(outgoing),
                f"-env:UserInstallation={profile_uri}",
                leaf,
            ],
            cwd=str(incoming),
            env=env,
            timeout=TIMEOUT_SECONDS,
            check=False,
            capture_output=True,
            start_new_session=True,
        )
        produced = list(outgoing.glob("*.pdf"))
        if len(produced) != 1:
            return b""
        return produced[0].read_bytes()


def _zip_is_bounded(blob: bytes) -> bool:
    try:
        archive = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile:
        return False
    total = 0
    for info in archive.infolist():
        name = info.filename.replace("\\", "/")
        parts = [part for part in name.split("/") if part not in ("", ".")]
        if not parts or any(part == ".." for part in parts) or name.startswith("/"):
            return False
        if info.file_size < 0 or info.file_size > MAX_UNCOMPRESSED:
            return False
        total += info.file_size
        if total > MAX_UNCOMPRESSED:
            return False
    return True


def _fail(code: str, message: str) -> dict:
    return {
        "ok": False,
        "code": code,
        "error": message,
        "executed": False,
        "executes_macros": False,
        "fetches_urls": False,
    }
