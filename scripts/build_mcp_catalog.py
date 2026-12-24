"""Build docs/mcp-tools.json from the live tool schema and docs/mcp-tool-notes.json.

The schema, scope and idempotent flag come from the server. Output notes and the
other narrative fields come from the sidecar. A missing note fails the build.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from integra_print_mcp.server import tool_schema
from studio.mcpapi import SCOPES

NOTES = ROOT / "docs" / "mcp-tool-notes.json"
OUT = ROOT / "docs" / "mcp-tools.json"


def build() -> dict:
    notes = json.loads(NOTES.read_text(encoding="utf-8"))
    tools = []
    for item in tool_schema():
        name = item["name"]
        extra = notes.get(name)
        if not isinstance(extra, dict):
            raise SystemExit(f"sidecar has no notes for {name}")
        required = ("output_notes", "side_effects", "confirmation_required", "errors", "example")
        missing = [key for key in required if key not in extra]
        if missing:
            raise SystemExit(f"{name} notes missing {missing}")
        tools.append({
            "name": name,
            "purpose": item["description"],
            "input_schema": item["inputSchema"],
            "output_notes": extra["output_notes"],
            "scope": SCOPES[name],
            "side_effects": extra["side_effects"],
            "confirmation_required": bool(extra["confirmation_required"]),
            "idempotent": bool(item["annotations"]["idempotentHint"]),
            "errors": extra["errors"],
            "example": extra["example"],
        })
    known = set(notes)
    names = {item["name"] for item in tools}
    extra_names = sorted(known - names)
    if extra_names:
        raise SystemExit("sidecar names are not tools: " + ", ".join(extra_names))
    if len(tools) != 39 or len(SCOPES) != 39:
        raise SystemExit(f"expected 39 tools, got schema {len(tools)} scopes {len(SCOPES)}")
    return {
        "name": "integra-print",
        "version": "1.4.1",
        "tool_count": len(tools),
        "limits": {
            "mcp_http_body_bytes": 12000000,
            "pdf_bytes": 8388608,
            "note": "The MCP POST body may be 12000000 bytes so an 8 MiB PDF can arrive as base64. pdfguard rejects PDF bytes above 8 MiB. The studio web UI is not raised to that body size.",
        },
        "tools": tools,
    }


def main() -> None:
    payload = build()
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} tools={payload['tool_count']}")


if __name__ == "__main__":
    main()
