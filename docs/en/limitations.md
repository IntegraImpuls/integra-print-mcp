# Limitations

- File transport does not call a printer. CUPS, USB, a network printer and TSPL to a device stay experimental.
- The sample printer ids are examples. The public product is not bound to one Canon or one TSC device. An operator adds other ids in `printers.json`. Color on the sample Canon profile is not a verified feature.
- The server does not fetch a URL and does not connect to Google Drive, mail, Dropbox, OneDrive or any other store. Those stay separate connectors.
- Voice control is not implemented.
- The studio shell is Russian. Confirmation and acceptance pages are Russian and English. Tool descriptions in the MCP schema are English.
- The Docker image starts the studio only. It has qpdf and Poppler. It does not have LibreOffice, so office conversion needs the Debian install with `--with-office`, or the same tools on the host.
- Text and image imports become a raster PDF. Office conversion keeps a text layer when LibreOffice writes one. Exact margin millimetres are not measured back from that PDF.
- Pillow 13.0.0 is pinned. `pip-audit` reports CVE-2026-137940 until 13.1.0 is on PyPI. The audit stays enabled.
- There is no claim of a partnership with OpenAI, TSC, Canon or any other vendor.

The compatibility words are in [compatibility.md](compatibility.md).
