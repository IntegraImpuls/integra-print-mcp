# PDF import

`document_import` accepts `pdf_base64` from the client. It does not open a URL and it does not talk to Google Drive. Google Drive is UNSUPPORTED.

`studio/pdfguard.py` reads PDF names and object streams. A font subset is not treated as an action. JavaScript, launch actions, embedded files and encryption are rejected. An object header inside a declared stream is rejected, even when `endobj` is after `endstream`. The module does not rewrite a safe file and does not clean an unsafe one. The PDF cap is 8 MiB (`MAX_PDF_BYTES`). The MCP HTTP body cap is 12000000 bytes so the base64 form of an 8 MiB file can arrive. The studio web form is not raised to that MCP limit.

Rendering a preview uses `pdftoppm` when it is installed. If rendering exceeds its timeout the import is not kept (`PDF_RENDER_TIMEOUT`).

The catalog row keeps `synthetic` true. That flag is what `PRINT_MCP_ALLOW_REAL` already filters on, so the caller's import stays visible. The response also sets `source` to `client_bytes`. Do not rename `synthetic`.

`document_create` builds one black-and-white A4 page from text, including Cyrillic. It does not print.

File-backend import of a small passive PDF is VERIFIED when `pdftoppm` is present. Fetching a remote file is UNSUPPORTED.
