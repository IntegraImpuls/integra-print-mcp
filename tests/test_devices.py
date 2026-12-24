"""Operator printer profiles are visible and do not create a print job."""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.devices import catalog, find
from studio.mcpapi import capabilities, document_prepare, printers_list, printer_status_tool


def test_default_catalog_keeps_the_samples():
    rows = catalog(None)
    assert {row["id"] for row in rows} == {"tsc-te200", "canon-mp495"}
    assert all(row["compatibility"] == "sample" for row in rows)


def test_operator_profile_is_listed_and_not_printable():
    with tempfile.TemporaryDirectory() as raw:
        data = Path(raw)
        (data / "printers.json").write_text(json.dumps({
            "printers": [
                {"id": "office-laser", "name": "Office laser", "kind": "document", "queue": "Office-Laser"},
                {"id": "../cups", "name": "bad", "kind": "document", "queue": "Office-Laser"},
                {"id": "bad queue", "name": "bad", "kind": "label", "queue": "has space"},
            ]
        }), encoding="utf-8")
        listed = printers_list(data)
        ids = {row["id"] for row in listed["printers"]}
        assert ids == {"tsc-te200", "canon-mp495", "office-laser"}
        assert find(data, "office-laser")["compatibility"] == "operator-configured"
        from studio.mcpapi import _printer
        assert _printer("office-laser", data) == "office-laser"
        assert _printer("office-laser") == ""
        status = printer_status_tool(data, "office-laser")
        assert status["ok"] and status["device_status"] == "UNKNOWN" and status["paper_out_confirmed"] is False
        caps = capabilities("office-laser", data)
        assert caps["ok"] and caps["compatibility"] == "operator-configured"
        prepared = document_prepare(data, {"document_id": "missing", "printer": "office-laser", "pages": [1]})
        assert prepared["ok"] is False


def test_broken_catalog_does_not_replace_samples():
    with tempfile.TemporaryDirectory() as raw:
        data = Path(raw)
        (data / "printers.json").write_text("{", encoding="utf-8")
        assert {row["id"] for row in catalog(data)} == {"tsc-te200", "canon-mp495"}


if __name__ == "__main__":
    for fn in (
        test_default_catalog_keeps_the_samples,
        test_operator_profile_is_listed_and_not_printable,
        test_broken_catalog_does_not_replace_samples,
    ):
        print(fn.__name__)
        fn()
        print("ok", fn.__name__)
