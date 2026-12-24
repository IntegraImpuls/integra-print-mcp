# MCP connect

The endpoint is `POST /mcp` with one JSON-RPC body. Loopback is allowed until `INTEGRA_PRINT_ALLOW` adds CIDRs. The server name is `integra-print` and the version is `1.4.1`.

Create a bearer token with `scripts/make-client.sh`. The server stores only the SHA-256.

Initialize instructions tell the model that the server computes layout, that user words are not consent, and that `print_physical_confirm` only returns a page URL. Do not send `confirmed`, a code, or a phrase as a tool argument.

`idempotentHint` is set for `print_execute`, `print_cancel`, `printers_list`, `media_set`, `print_physical_confirm` and `print_batch_execute`. A result in `AWAITING_CONFIRMATION` or `DRAFT` is not cached. The same idempotency key with a different payload is a conflict.

The machine-readable list is [docs/mcp-tools.json](../mcp-tools.json).

This connect path on the file backend is VERIFIED by protocol tests. A cloud client, including ChatGPT, is UNSUPPORTED as a tested integration. A universal client can follow the same JSON-RPC pattern. That pattern is not a completed integration test.
