"""Read-only native installation probe. Never log the bootstrap token."""
import json
from pathlib import Path
from urllib.request import Request, urlopen

token = Path("/etc/integra-print/initial-token").read_text().strip()
request = Request("http://127.0.0.1:8092/mcp",
                  json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode(),
                  {"Content-Type": "application/json", "Authorization": "Bearer " + token})
with urlopen(request, timeout=10) as response:
    tools = json.load(response)["result"]["tools"]
assert {"document_create", "print_prepare", "label_layout"} <= {tool["name"] for tool in tools}
print("Authenticated tools/list:", len(tools))
