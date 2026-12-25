"""Check the checked-in AI index against the live MCP tool schema and catalog."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

INDEX = ROOT / "docs" / "ai" / "index.json"
CATALOG = ROOT / "docs" / "mcp-tools.json"


def live_tools() -> list[dict]:
    from integra_print_mcp.server import tool_schema
    return tool_schema()


def expected() -> dict:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    details = {item["name"]: item for item in catalog["tools"]}
    live = live_tools()
    if {item["name"] for item in live} != set(details):
        raise SystemExit("AI index sources disagree on tool names; run scripts/build_mcp_catalog.py first")
    return {
        "server": {"name": catalog["name"], "version": catalog["version"]},
        "tools": live,
        "authorization_and_effects": [
            {
                "name": item["name"],
                "scope": details[item["name"]]["scope"],
                "side_effects": details[item["name"]]["side_effects"],
                "confirmation_required": details[item["name"]]["confirmation_required"],
                "idempotent": details[item["name"]]["idempotent"],
            }
            for item in live
        ],
    }


def main() -> int:
    target = expected()
    if sys.argv[1:] == ["--write"]:
        INDEX.write_text(json.dumps(target, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {INDEX.relative_to(ROOT)}: {len(target['tools'])} tools")
        return 0
    if sys.argv[1:]:
        print("usage: python3 scripts/check_ai_index.py [--write]")
        return 2
    actual = json.loads(INDEX.read_text(encoding="utf-8"))
    if actual != target:
        print("docs/ai/index.json is stale. Regenerate it with:")
        print("  python3 scripts/check_ai_index.py --write")
        return 1
    print(f"AI MCP index matches live tools/list: {len(target['tools'])} tools")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
