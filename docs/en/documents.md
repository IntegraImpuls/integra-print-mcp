# Documents

Point `PRINT_MCP_CATALOG` at a JSON file like `examples/catalog.json`. By default only objects with `"synthetic": true` are returned.

`synthetic` stays the catalog-visibility flag. Caller imports are stored with `synthetic` true so the same filter still returns them, and with `source` set to `client_bytes`. The server did not fetch those bytes. Do not rename `synthetic`.

The MCP request body limit is 12000000 bytes. A PDF inside that body is still rejected above 8 MiB.

`document_prepare` builds an A4 job for a CUPS queue. It does not load a private accounting system. Uploading an arbitrary PDF is not in this version.
