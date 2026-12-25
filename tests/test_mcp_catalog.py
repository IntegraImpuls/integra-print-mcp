"""The published tool catalog matches the server schema and has 39 tools."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from build_mcp_catalog import build


def main():
    catalog = build()
    names = [item["name"] for item in catalog["tools"]]
    assert catalog["tool_count"] == 39
    assert len(names) == 39
    assert len(set(names)) == 39
    assert "document_import" in names
    assert "print_physical_confirm" in names
    saved = json.loads((ROOT / "docs" / "mcp-tools.json").read_text(encoding="utf-8"))
    assert saved == catalog
    confirm = next(item for item in catalog["tools"] if item["name"] == "print_physical_confirm")
    assert confirm["idempotent"] is True
    assert confirm["confirmation_required"] is False
    assert confirm["scope"] == "print.prepare"
    imported = next(item for item in catalog["tools"] if item["name"] == "document_import")
    assert imported["input_schema"]["additionalProperties"] is False
    props = imported["input_schema"]["properties"]
    assert "pdf_base64" in props and "content_base64" in props and "chunk_base64" in props
    assert imported["input_schema"]["required"] == []
    assert catalog["limits"]["mcp_http_body_bytes"] == 12000000
    assert catalog["limits"]["pdf_bytes"] == 8388608
    print("mcp catalog ok")


if __name__ == "__main__":
    main()
