# Upgrade from 1.3.0

1.4.0 was never published. 1.4.1 is the release candidate that follows 1.3.0.

1. Keep `STUDIO_DATA`. The opener adds `print_batches`, `imported_docs` and `physical_accepts`, plus nullable columns on existing tables. It does not drop tables.
2. Install the same `requirements.txt`. There is no new Python PDF library.
3. Restart the studio and the MCP process. Clients should refresh `tools/list`. The server version is `1.4.1` and there are 39 tools.
4. Existing scopes still cover the new tools. A token that already had `documents.preview` can import a PDF. A token that already had `print.execute` can execute a batch.
5. Leave `STUDIO_TRANSPORT=file` until you have run the file-backend smoke script.

The MCP body limit is now 12000000 bytes. A PDF is still limited to 8 MiB.

File backend: VERIFIED after the tests in this tree pass. CUPS, USB, network printers and TSPL: EXPERIMENTAL. Linux GitHub CI: EXPERIMENTAL.
