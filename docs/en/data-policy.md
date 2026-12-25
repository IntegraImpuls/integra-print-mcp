# Data policy

This tree does not include a cloud account, a customer file, or a personal document.

| Data | Where it goes |
|---|---|
| Bearer token | SHA-256 only, in the auth file you provide |
| Drafts, jobs, batches, imports | `STUDIO_DATA`, on disk |
| Imported PDF | `STUDIO_DATA/imports`, for that client, until delete or expiry sweep |
| `synthetic` | Catalog-visibility flag. Caller imports keep it true |
| `source=client_bytes` | The bytes came from the client, not from a URL |
| Acceptance phrase | Typed on the page. It is not a tool argument and it is not stored as a reusable secret in the tool schema |
| Preview PNG | Server raster, not a generative image |

Abandoned imports are removed by the expiry sweep. A document already handed to a printer is not deleted by `document_delete`.

No Google Drive, ChatGPT, voice, or other cloud store was tested here. Those integrations are UNSUPPORTED. A pattern where some other program calls this MCP server is only a pattern, not a completed integration test.
