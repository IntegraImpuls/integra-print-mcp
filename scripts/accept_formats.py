#!/usr/bin/env python3
"""Synthetic end-to-end acceptance of PDF, Office, text and image imports.

Uses MCP dispatch with isolated STUDIO_DATA and file transport. It never uses a
physical printer, network client, or external input.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import sqlite3
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FORMATS = ("pdf", "docx", "xlsx", "pptx", "odt", "ods", "txt", "png", "jpg")


def _image_bytes(kind: str) -> bytes:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (320, 180), "white")
    ImageDraw.Draw(image).text((12, 12), "Synthetic acceptance sample", fill="black")
    raw = io.BytesIO()
    image.save(raw, format={"png": "PNG", "jpg": "JPEG"}[kind])
    return raw.getvalue()


def _zip_bytes(entries: dict[str, str]) -> bytes:
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, value in entries.items():
            archive.writestr(name, value)
    return raw.getvalue()


def _office_bytes(kind: str) -> bytes:
    if kind == "docx":
        return _zip_bytes({
            "[Content_Types].xml": '''<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>''',
            "_rels/.rels": '''<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>''',
            "word/document.xml": '''<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Synthetic format acceptance sample</w:t></w:r></w:p><w:sectPr/></w:body></w:document>''',
        })
    if kind == "xlsx":
        return _zip_bytes({
            "[Content_Types].xml": '''<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>''',
            "_rels/.rels": '''<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>''',
            "xl/workbook.xml": '''<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sample" sheetId="1" r:id="rId1"/></sheets></workbook>''',
            "xl/_rels/workbook.xml.rels": '''<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>''',
            "xl/worksheets/sheet1.xml": '''<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Synthetic format acceptance sample</t></is></c></row></sheetData></worksheet>''',
        })
    if kind == "pptx":
        return _zip_bytes({
            "[Content_Types].xml": '''<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/><Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/></Types>''',
            "_rels/.rels": '''<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/></Relationships>''',
            "ppt/presentation.xml": '''<?xml version="1.0"?><p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst><p:sldSz cx="9144000" cy="5143500"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>''',
            "ppt/_rels/presentation.xml.rels": '''<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/></Relationships>''',
            "ppt/slides/slide1.xml": '''<?xml version="1.0"?><p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr><p:sp><p:nvSpPr><p:cNvPr id="2" name="Synthetic sample"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="600000" y="700000"/><a:ext cx="7700000" cy="1700000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr sz="2400"/><a:t>Synthetic format acceptance sample</a:t></a:r><a:endParaRPr lang="en-US"/></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>''',
        })
    if kind in {"odt", "ods"}:
        office_ns = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
        text_ns = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
        table_ns = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
        if kind == "odt":
            body = f'<office:text xmlns:office="{office_ns}" xmlns:text="{text_ns}"><text:p>Synthetic format acceptance sample</text:p></office:text>'
            mime = "application/vnd.oasis.opendocument.text"
        else:
            body = f'<office:spreadsheet xmlns:office="{office_ns}" xmlns:text="{text_ns}" xmlns:table="{table_ns}"><table:table table:name="Sample"><table:table-row><table:table-cell office:value-type="string"><text:p>Synthetic format acceptance sample</text:p></table:table-cell></table:table-row></table:table></office:spreadsheet>'
            mime = "application/vnd.oasis.opendocument.spreadsheet"
        content = f'<?xml version="1.0" encoding="UTF-8"?><office:document-content xmlns:office="{office_ns}" xmlns:text="{text_ns}" xmlns:table="{table_ns}" office:version="1.2"><office:body>{body}</office:body></office:document-content>'
        manifest = f'''<?xml version="1.0" encoding="UTF-8"?><manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2"><manifest:file-entry manifest:full-path="/" manifest:media-type="{mime}"/><manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/></manifest:manifest>'''
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as archive:
            archive.writestr("mimetype", mime, compress_type=zipfile.ZIP_STORED)
            archive.writestr("content.xml", content, compress_type=zipfile.ZIP_DEFLATED)
            archive.writestr("META-INF/manifest.xml", manifest, compress_type=zipfile.ZIP_DEFLATED)
        return raw.getvalue()
    raise ValueError(kind)


def sample(kind: str) -> tuple[bytes, str]:
    if kind == "pdf":
        from PIL import Image, ImageDraw
        page = Image.new("RGB", (640, 900), "white")
        ImageDraw.Draw(page).text((32, 32), "Synthetic format acceptance sample", fill="black")
        raw = io.BytesIO()
        page.save(raw, format="PDF", resolution=120)
        return raw.getvalue(), "application/pdf"
    if kind in {"png", "jpg"}:
        return _image_bytes(kind), {"png": "image/png", "jpg": "image/jpeg"}[kind]
    if kind == "txt":
        return "Тест печати\nSynthetic format acceptance sample\nSecond line.".encode(), "text/plain"
    office_types = {
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "odt": "application/vnd.oasis.opendocument.text",
        "ods": "application/vnd.oasis.opendocument.spreadsheet",
    }
    if kind in office_types:
        return _office_bytes(kind), office_types[kind]
    raise ValueError(kind)


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def run() -> dict:
    if os.environ.get("STUDIO_TRANSPORT") != "file":
        raise RuntimeError("Refusing to run unless STUDIO_TRANSPORT=file")
    raw_data = os.environ.get("STUDIO_DATA", "").strip()
    if not raw_data:
        raise RuntimeError("Set STUDIO_DATA to a fresh isolated temporary directory")
    data = Path(raw_data).resolve()
    _need(data.is_dir(), f"STUDIO_DATA is not a directory: {data}")
    _need(not any(data.iterdir()), f"STUDIO_DATA must be empty and fresh: {data}")

    from studio.web import _bootstrap
    from studio.mcpapi import approve_any, dispatch
    _bootstrap(data)
    actor = "accept-formats-synthetic"
    report: dict = {
        "result": "running",
        "transport": "file",
        "physical_enabled": False,
        "data_dir": str(data),
        "formats": [],
    }

    for number, kind in enumerate(FORMATS, start=1):
        blob, media_type = sample(kind)
        import_args = {
            "content_base64": base64.b64encode(blob).decode("ascii"),
            "media_type": media_type,
            "display_name": f"synthetic-{kind}",
            "title": f"Synthetic {kind} sample",
            "idempotency_key": f"format-{kind}-import",
        }
        imported = dispatch(actor, "document_import", import_args)
        _need(imported.get("ok") is True, f"{kind} import failed: {imported}")
        _need(imported.get("status") == "stored", f"{kind} import not stored: {imported}")
        original_sha = hashlib.sha256(blob).hexdigest()
        _need(imported.get("sha256") == original_sha, f"{kind} original SHA-256 mismatch")
        stored = dispatch(actor, "document_import_status", {"document_id": imported["document_id"]})
        _need(stored.get("ok") is True and stored.get("sha256") == original_sha, f"{kind} stored original SHA-256 mismatch: {stored}")
        preview = dispatch(actor, "document_preview", {"document_id": imported["document_id"], "page": 1})
        _need(preview.get("ok") is True, f"{kind} preview failed: {preview}")
        preview_bytes = base64.b64decode(preview.get("png_base64") or "", validate=True)
        _need(preview_bytes.startswith(b"\x89PNG\r\n\x1a\n"), f"{kind} preview is not a PNG")

        imported_again = dispatch(actor, "document_import", import_args)
        _need(imported_again.get("duplicate") is True, f"{kind} repeated import not idempotent: {imported_again}")
        _need(imported_again.get("document_id") == imported.get("document_id"), f"{kind} duplicate changed document id")

        prepared = dispatch(actor, "document_prepare", {
            "document_id": imported["document_id"],
            "pages": [1],
            "copies": 1,
            "printer": "canon-mp495",
        })
        _need(prepared.get("ok") is True, f"{kind} document prepare failed: {prepared}")
        _need(prepared.get("status") == "AWAITING_CONFIRMATION", f"{kind} unexpected prepare status: {prepared}")
        job_id = prepared["job_id"]
        spool = data / "spool" / f"{job_id}.png"
        _need(spool.is_file() and spool.stat().st_size > 0, f"{kind} spool PNG missing")

        denied = dispatch(actor, "print_execute", {"job_id": job_id, "idempotency_key": f"format-{kind}-denied"})
        _need(denied.get("ok") is False and denied.get("status") == "AWAITING_CONFIRMATION", f"{kind} executed without approval: {denied}")
        with sqlite3.connect(data / "studio.db") as conn:
            row = conn.execute("SELECT confirm_code FROM mcp_docjobs WHERE id=?", (job_id,)).fetchone()
        _need(bool(row and row[0]), f"{kind} confirmation code unavailable")
        approval_error = approve_any(data, job_id, row[0])
        _need(approval_error is None, f"{kind} synthetic file confirmation failed: {approval_error}")

        key = f"format-{kind}-execute"
        executed = dispatch(actor, "print_execute", {"job_id": job_id, "idempotency_key": key})
        _need(executed.get("ok") is True and executed.get("status") == "accepted_file", f"{kind} file execution failed: {executed}")
        _need(executed.get("sent") is False, f"{kind} execution was unexpectedly sent: {executed}")
        status = dispatch(actor, "print_status", {"job_id": job_id})
        _need(status.get("ok") is True and status.get("status") == "accepted_file", f"{kind} status mismatch: {status}")
        history = dispatch(actor, "print_history", {})
        _need(history.get("ok") is True and any(row.get("id") == job_id and row.get("status") == "accepted_file" for row in history.get("jobs", [])), f"{kind} history missing accepted file: {history}")
        from PIL import Image
        for raster in [io.BytesIO(preview_bytes), spool]:
            with Image.open(raster) as image:
                low, high = image.convert("L").getextrema()
                _need(high - low > 40, f"{kind} blank page")
        if kind in {"docx", "xlsx", "pptx", "odt", "ods"}:
            import subprocess
            pdf = data / "imports" / "blobs" / (imported["print_sha256"] + ".pdf")
            text = subprocess.check_output(["pdftotext", str(pdf), "-"], timeout=10)
            _need(b"Synthetic" in text, f"{kind} lost sample text")
        spool_size = spool.stat().st_size
        duplicate = dispatch(actor, "print_execute", {"job_id": job_id, "idempotency_key": key})
        _need(duplicate.get("duplicate") is True and duplicate.get("status") == "accepted_file", f"{kind} duplicate execute mismatch: {duplicate}")
        _need(spool.is_file() and spool.stat().st_size == spool_size, f"{kind} duplicate changed spool")
        report["formats"].append({
            "kind": kind,
            "input_bytes": len(blob),
            "original_sha256": original_sha,
            "preview_png_bytes": len(preview_bytes),
            "document_id": imported["document_id"],
            "job_id": job_id,
            "status": status["status"],
            "history_status": "accepted_file",
            "spool_png_bytes": spool_size,
            "import_duplicate": True,
            "execute_duplicate": True,
            "physical_sent": False,
        })
        print(f"PASS {number}/{len(FORMATS)} {kind}: import, original SHA, preview, prepare, file execute, status, history, duplicate")

    report["result"] = "PASS"
    report["count"] = len(report["formats"])
    return report


if __name__ == "__main__":
    try:
        result = run()
    except Exception as exc:
        result = {"result": "FAIL", "error": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(result, ensure_ascii=False, indent=2), file=sys.stderr)
        raise
    print(json.dumps(result, ensure_ascii=False, indent=2))
