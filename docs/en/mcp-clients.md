# MCP clients

Streamable HTTP, stateless JSON-RPC, protocol `2025-06-18`.

URL: `http://127.0.0.1:8092/mcp`

Header: `Authorization: Bearer <token>`

A stdio helper is `python -m integra_print_mcp.stdio_proxy`. Set `PRINT_MCP_URL` and `PRINT_MCP_TOKEN_FILE`. The helper does not print the token.

`tools/list` returns the tools allowed by the token's scopes. There are 39 tools in the server. A narrow token sees fewer.

The server does not push `listChanged`. Refresh the client after an upgrade.
