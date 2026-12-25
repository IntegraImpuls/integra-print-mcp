# Upgrade from 1.3.0

Upgrade to version 1.5.0 using the latest project source from the [release page](https://github.com/IntegraImpuls/integra-print-mcp/releases/latest). Read the [release notes](release-notes.md), [installation guide](installation.md), and [security policy](../../SECURITY.md).

1. Keep `STUDIO_DATA`. The opener adds `print_batches`, `imported_docs` and `physical_accepts`, plus nullable columns on existing tables. It does not drop tables.
2. Install the same `requirements.txt`. There is no new Python PDF library.
3. Restart the studio and the MCP process. Clients should refresh `tools/list`. The server version is `1.5.0` and there are 39 tools.
4. Existing scopes still cover the new tools. A token that already had `documents.preview` can import a PDF. A token that already had `print.execute` can execute a batch.
5. Leave `STUDIO_TRANSPORT=file` until you have run the file-backend smoke script.

The MCP body limit is now 12000000 bytes. A PDF is still limited to 8 MiB.

File backend: VERIFIED after the tests in this tree pass. CUPS, USB, network printers and TSPL: EXPERIMENTAL. Linux GitHub CI: EXPERIMENTAL.
