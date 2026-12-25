"""Run LibreOffice on bytes the caller already holds.

The converter writes a private profile that disables macros, then starts
``soffice`` with a stripped environment and a timeout. It does not fetch a
URL, open a caller path, or pass the document to a printer. If ``soffice``
is absent the result is ``CONVERSION_UNAVAILABLE`` and nothing is spawned.

The process runs as the service user inside a user, mount and network
namespace. A second system account would need a setuid helper or a root
supervisor. The service user cannot switch uid, so this release does not
add that privileged component. The mount namespace hides the configured
service directories instead, including a non-default ``STUDIO_DATA``.
"""
from __future__ import annotations

import io
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import zipfile
from pathlib import Path

from studio.convert import MACRO_LOCKDOWN_XCU, _OFFICE_SUFFIX

TIMEOUT_SECONDS = 45
MAX_PDF_BYTES = 8 * 1024 * 1024
MAX_UNCOMPRESSED = 32 * 1024 * 1024
_OFFICE_LOCK = threading.Lock()


def execute_office(blob: bytes, kind: str, display_name: str = "") -> dict:
    del display_name
    suffix = _OFFICE_SUFFIX.get(kind)
    if suffix is None or not blob.startswith(b"PK\x03\x04"):
        return _fail("INVALID_OFFICE", "Office bytes are not a supported zip container.")
    if not _zip_is_bounded(blob):
        return _fail("INVALID_OFFICE", "Office archive is not a bounded zip. It was not opened.")
    soffice = shutil.which("soffice")
    unshare = shutil.which("unshare")
    prlimit = shutil.which("prlimit")
    if not soffice or not unshare or not prlimit:
        return _fail(
            "CONVERSION_UNAVAILABLE",
            "LibreOffice conversion needs soffice, unshare and prlimit. Nothing ran.",
        )
    leaf = "document" + suffix
    try:
        pdf = _run(prlimit, unshare, soffice, blob, leaf)
    except subprocess.TimeoutExpired:
        return _fail("CONVERSION_TIMEOUT", "LibreOffice exceeded the time limit. Nothing was printed.")
    except _Busy:
        return _fail("CONVERSION_BUSY", "Another conversion is still running.")
    except _HideRejected:
        return _fail(
            "CONVERSION_FAILED",
            "A configured service directory cannot be hidden. LibreOffice was not started.",
        )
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
        "network_isolated": True,
        "mount_isolated": True,
    }


class _Busy(Exception):
    pass


class _HideRejected(Exception):
    pass


# Mounting these would hide the system soffice needs, or the conversion
# directory itself. A configured service path that resolves here is refused.
_HIDE_ROOTS = frozenset({
    "/",
    "/tmp",
    "/var",
    "/var/tmp",
    "/usr",
    "/bin",
    "/sbin",
    "/lib",
    "/lib64",
    "/proc",
    "/dev",
    "/sys",
    "/run",
    "/etc",
    "/opt",
    "/Users",
    "/private",
    "/private/tmp",
})

_ALWAYS_HIDE = (
    "/var/lib/integra-print",
    "/opt/integra-print",
    "/etc/integra-print",
    "/home",
    "/root",
)


def _service_candidates() -> list[str]:
    """Directories the running service actually uses. Not document names."""
    found: list[str] = []
    configured = os.environ.get("STUDIO_DATA", "").strip()
    if configured:
        found.append(configured)
    else:
        found.append(str(Path(__file__).resolve().parents[1] / "var"))
    found.append(str(Path(__file__).resolve().parents[1]))
    auth = os.environ.get("PRINT_MCP_AUTH", "").strip()
    if auth:
        found.append(str(Path(auth).parent))
    found.extend(_ALWAYS_HIDE)
    return found


def _accept_hide(raw: str, work: Path) -> str | None:
    if not raw or "\n" in raw or "\x00" in raw or raw.startswith("-"):
        raise _HideRejected()
    path = Path(raw)
    if not path.is_absolute():
        path = Path.cwd() / path
    try:
        resolved = path.resolve(strict=False)
    except OSError as exc:
        raise _HideRejected() from exc
    text = str(resolved)
    if text in _HIDE_ROOTS:
        raise _HideRejected()
    if not resolved.is_dir():
        return None
    if resolved == work or work.is_relative_to(resolved) or resolved.is_relative_to(work):
        raise _HideRejected()
    return text


def _hide_targets(work: Path) -> list[str]:
    chosen: list[str] = []
    for raw in _service_candidates():
        accepted = _accept_hide(raw, work)
        if accepted and accepted not in chosen:
            chosen.append(accepted)
    if not chosen:
        raise _HideRejected()
    return chosen


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def _run(prlimit: str, unshare: str, soffice: str, blob: bytes, leaf: str) -> bytes:
    if not _OFFICE_LOCK.acquire(blocking=False):
        raise _Busy()
    try:
        return _convert(prlimit, unshare, soffice, blob, leaf)
    finally:
        _OFFICE_LOCK.release()


_WRAPPER = """#!/bin/sh
set -eu
mount --make-rprivate /
hide() {
  target=$1
  case "$target" in
    ""|/|/tmp|/var|/var/tmp|/usr|/bin|/sbin|/lib|/lib64|/proc|/dev|/sys|/run|/etc|/opt|/Users|/private|/private/tmp|-* )
      echo "hide refused" >&2
      exit 1
      ;;
  esac
  if [ ! -d "$target" ]; then
    return 0
  fi
  mount -t tmpfs -o mode=000,nosuid,nodev,noexec tmpfs "$target"
}
while [ "$#" -gt 0 ]; do
  case "$1" in
    --hide)
      [ "$#" -ge 2 ] || exit 1
      hide "$2"
      shift 2
      ;;
    --)
      shift
      break
      ;;
    *)
      echo "bad wrapper arg" >&2
      exit 1
      ;;
  esac
done
cd "$(dirname "$0")"
exec "$@"
"""


def _convert(prlimit: str, unshare: str, soffice: str, blob: bytes, leaf: str) -> bytes:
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
        hides = _hide_targets(root.resolve())
        source = incoming / leaf
        source.write_bytes(blob)
        os.chmod(source, 0o600)
        wrapper = incoming / "run-convert"
        wrapper.write_text(_WRAPPER, encoding="utf-8")
        os.chmod(wrapper, 0o700)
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
        argv = [
            prlimit,
            "--as=2147483648",
            "--nproc=64",
            "--",
            unshare,
            "--user",
            "--mount",
            "--net",
            "--map-root-user",
            "--",
            str(wrapper),
        ]
        for hide in hides:
            argv.extend(("--hide", hide))
        argv.append("--")
        argv.extend((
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
        ))
        proc = subprocess.Popen(
            argv,
            cwd=str(incoming),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            proc.communicate(timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            _kill_group(proc)
            raise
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
