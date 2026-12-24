# MCP clients

Streamable HTTP, stateless JSON-RPC, protocol `2025-06-18`.

URL: `http://127.0.0.1:8092/mcp`

Header: `Authorization: Bearer <token>`

A stdio helper is `python -m integra_print_mcp.stdio_proxy`. Set `PRINT_MCP_URL` and `PRINT_MCP_TOKEN_FILE`. The helper does not print the token.

`tools/list` returns the tools allowed by the token's scopes. There are 39 tools in the server. A narrow token sees fewer.

The server does not push `listChanged`. Refresh the client after an upgrade.

## Connection boundaries

The automated tests exercise HTTP requests and a local file backend. These client recipes are unverified. For Codex, Cursor or VS Code, configure an MCP stdio server with the absolute path to the checkout's virtualenv Python, arguments `-m integra_print_mcp.stdio_proxy`, the checkout as working directory and the two environment variables above. For Open WebUI use an MCP Streamable HTTP connection with a private reachable endpoint and the bearer header if supported. Check the visible tools before preparing a draft.

ChatGPT cannot reach your machine's loopback. A remote deployment needs an authenticated HTTPS gateway supporting the client's authorization flow. A local static bearer file alone does not provide OAuth. Only connect a trusted gateway, test read-only discovery first, and never enter a print token in chat. There is no bundled gateway or hosted print service.

No registry manifest is shipped. This checkout is neither a published registry package nor a publicly accessible MCP endpoint. See the [official registry guide](https://modelcontextprotocol.io/registry/quickstart). Never advertise a private printer endpoint.
