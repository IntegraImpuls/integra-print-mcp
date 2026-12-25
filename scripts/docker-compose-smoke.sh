#!/bin/sh
# Start the local file-only stack and verify Studio plus authenticated MCP.
set -eu

if [ -z "${PRINT_MCP_AUTH_FILE:-}" ]; then
  echo "Set PRINT_MCP_AUTH_FILE to an absolute auth.json path." >&2
  exit 2
fi
if [ -z "${PRINT_MCP_TOKEN:-}" ]; then
  echo "Set PRINT_MCP_TOKEN to a token whose SHA-256 is in auth.json." >&2
  exit 2
fi

compose_project="${COMPOSE_PROJECT_NAME:-integra-print}"
docker compose -p "$compose_project" -f packaging/docker/compose.yml up -d --build

STUDIO_HOST_PORT="${STUDIO_HOST_PORT:-8088}" \
MCP_HOST_PORT="${MCP_HOST_PORT:-8092}" \
PRINT_MCP_TOKEN="$PRINT_MCP_TOKEN" python3 - <<'PY'
import json
import os
import time
import urllib.error
import urllib.request

def get_health():
    port = os.environ.get("STUDIO_HOST_PORT", "8088")
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
        return json.load(r)

health = None
for _ in range(40):
    try:
        health = get_health()
        break
    except (OSError, urllib.error.URLError):
        time.sleep(1)
assert health and health.get("ok") is True
assert health.get("transport") == "file", health
assert health.get("physical_print") is False, health

url = "http://127.0.0.1:" + os.environ.get("MCP_HOST_PORT", "8092") + "/mcp"
body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-06-18", "capabilities": {},
    "clientInfo": {"name": "compose-smoke", "version": "1"}
}}).encode()

# The Studio health check runs before the MCP container starts.
for attempt in range(30):
    try:
        urllib.request.urlopen(urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}), timeout=3)
        raise AssertionError("MCP accepted a request without a bearer token")
    except urllib.error.HTTPError as e:
        assert e.code == 401, f"expected unauthenticated MCP 401, got {e.code}"
        break
    except OSError:
        if attempt == 29:
            raise
        time.sleep(1)

request = urllib.request.Request(url, data=body, headers={
    "Content-Type": "application/json",
    "Authorization": "Bearer " + os.environ["PRINT_MCP_TOKEN"],
})
with urllib.request.urlopen(request, timeout=5) as response:
    reply = json.load(response)
assert reply.get("jsonrpc") == "2.0" and reply.get("id") == 1, reply
assert reply.get("result", {}).get("serverInfo", {}).get("name") == "integra-print", reply
print("compose smoke ok: file transport, physical_print=false, MCP token required")
PY
