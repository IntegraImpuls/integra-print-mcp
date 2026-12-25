# PDF import

`document_import` accepts `pdf_base64` from the client. It does not open a URL and it does not talk to Google Drive. Google Drive is UNSUPPORTED.

Acceptance uses `qpdf` and `pdfinfo`, not a text scan. A file is kept only when `qpdf --check` exits 0, the qpdf object graph has no active-content name, and `pdfinfo` does not report JavaScript. Warnings and xref reconstruction are refusals. The bytes stored for printing are the qpdf rewrite. `sha256` is the caller's file. `print_sha256` is the rewrite. `pdfguard.py` still names objects for unit checks and is not the accept path. JavaScript, a `javascript:` or `file:` URI, launch actions, embedded files and encryption are rejected. A font subset and the letters `/JavaScript` drawn in a content stream are not actions. The PDF cap is 8 MiB (`MAX_PDF_BYTES`). Parser stdout above 16 MiB is `PDF_SIZE_LIMIT`. The MCP HTTP body cap is 12000000 bytes so the base64 form of an 8 MiB file can arrive. The studio web form is not raised to that MCP limit. `qpdf` must be installed. If it is missing the import is refused.

Rendering a preview uses `pdftoppm` when it is installed. If rendering exceeds its timeout the import is not kept (`PDF_RENDER_TIMEOUT`).

The catalog row keeps `synthetic` true. That flag is what `PRINT_MCP_ALLOW_REAL` already filters on, so the caller's import stays visible. The response also sets `source` to `client_bytes`. Do not rename `synthetic`.

`document_create` builds one black-and-white A4 page from text, including Cyrillic. It does not print.

File-backend import of a small passive PDF is VERIFIED when `pdftoppm` is present. Fetching a remote file is UNSUPPORTED.
