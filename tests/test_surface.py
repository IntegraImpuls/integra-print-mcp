"""Release surface: 39 tools, loopback default, file transport, no self-approval."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from integra_print_mcp.server import tool_schema
from studio.mcpapi import SCOPES, print_execute
from studio.web import ip_allowed


def main():
    os.environ.pop("INTEGRA_PRINT_ALLOW", None)
    names = [item["name"] for item in tool_schema()]
    assert len(names) == 39, names
    assert len(SCOPES) == 39
    assert "document_import" in names and "print_physical_confirm" in names
    assert set(names) == set(SCOPES)
    assert SCOPES["media_set"] == "labels.prepare"
    assert SCOPES["print_execute"] == "print.execute"
    assert ip_allowed("127.0.0.1") is True
    assert ip_allowed("203.0.113.10") is False
    assert ip_allowed("172.18.0.1") is False
    compose = (ROOT / "packaging/docker/compose.yml").read_text()
    assert '127.0.0.1:${STUDIO_HOST_PORT:-8088}:8088' in compose
    assert '127.0.0.1:${MCP_HOST_PORT:-8092}:8092' in compose
    assert "0.0.0.0:8088" not in compose
    assert "0.0.0.0:8092" not in compose
    assert "INTEGRA_PRINT_ALLOW: 172.16.0.0/12" in compose
    os.environ["INTEGRA_PRINT_ALLOW"] = "172.16.0.0/12"
    assert ip_allowed("172.18.0.1") is True
    assert ip_allowed("198.51.100.91") is False
    assert ip_allowed("203.0.113.10") is False
    os.environ.pop("INTEGRA_PRINT_ALLOW", None)
    blocked = print_execute(Path(tempfile.mkdtemp()), {"confirmed": True, "print_token": "x"})
    assert blocked["ok"] is False
    assert blocked["sent"] is False
    print("surface ok")


if __name__ == "__main__":
    main()
