# Changelog

## Unreleased

Not published. The public tag remains v1.3.0.

- Docker Compose sets `INTEGRA_PRINT_ALLOW=172.16.0.0/12` and still publishes only `127.0.0.1:8088`. Without that bridge entry the studio answers 403 to the host, because the TCP peer is the Docker proxy.
- `SBOM.md` records the Python freeze and the Debian qpdf and Poppler versions from the file-transport image. The image's qpdf is the Bookworm package, not the Debian 13 package used on the native install.

- A `javascript:`, `vbscript:`, or `file:` URI in the qpdf object graph is rejected, including a hex-encoded URI and a `/Next` chain. An ordinary `https` link is still accepted.
- PDF acceptance uses `qpdf` together with `pdfinfo`. Exit 0 is required. A warning, an xref reconstruction, or a parser disagreement is a refusal. The stored print bytes are the qpdf rewrite. `sha256` is the original file and `print_sha256` is the rewrite. `pdfguard.py` remains a name-level check and is not the accept path.
- `qpdf` and `poppler-utils` are installed by the CI job and the file-transport image.
- `requirements.txt` pins `pillow==13.0.0`. On Python 3.12, `pip-audit` reports only CVE-2026-137940. Pillow 13.1.0 is not on PyPI. The audit is not ignored.
- `printers.json` can add an operator printer id. The sample ids stay `tsc-te200` and `canon-mp495`. A configured printer is listed with status UNKNOWN. Preparing a job for it is refused. Queue names cannot contain a path.

## 1.5.0 — release candidate, not published

The candidate adds qpdf as the PDF structural check, separate original and print hashes, client-bytes import for text, HTML, Markdown, images and office files, chunked transfer, operator printer profiles that do not copy the sample calibration, and Russian and English confirm pages. Publication is waiting on the dependency audit: Pillow 13.0.0 still matches CVE-2026-137940, and 13.1.0 is not on PyPI. pip-audit is not disabled.

## 1.4.1 — release candidate

1.4.0 was never published. 1.4.1 adds the document and batch tools that 1.3.0 did not ship.

- 39 MCP tools. The new English tools are document import and create, batch prepare and execute, consent refresh, and physical acceptance.
- The server computes layout. `print_execute` does not print twice. `print_physical_confirm` only returns a page URL and never sets `owner_verified`.
- PDF bytes are checked by the in-tree `pdfguard` module. The PDF cap is 8 MiB. The MCP HTTP body cap is 12000000 bytes so that base64 can arrive. No new PDF library was added. A declared stream that contains another object header is rejected, including a dictionary whose `endobj` sits after `endstream`, a signed header, a stream without `/Length`, and a generation sign written against the object number. Text drawn inside an ordinary content stream is not treated as an action. This is not a full PDF parser. The latest local check of that rule has not had a second independent review.
- Caller imports stay `synthetic=true`, which is the catalog-visibility flag, and add `source=client_bytes`.
- File transport is VERIFIED by the tests in this tree. CUPS, USB, network printers and TSPL stay EXPERIMENTAL. Linux GitHub CI is EXPERIMENTAL until a public workflow run exists. Google Drive, ChatGPT, voice and other clouds were not tested here.
- `pip-audit -r requirements.txt` fails closed. The Python 3.10 proof environment has Pillow 12.3.0. Python 3.12 resolves Pillow 13.0.0, and CVE-2026-137940 still has no published fix. The workflow does not skip that result.

## 1.3.0 — first public release

Integra Print MCP 1.3.0 is the first public release.

- 26 MCP tools, including recorded-roll changes.
- Browser label editor and shared templates.
- Server layout and server raster. The browser picture is not the print master.
- Label sizes 100×50 mm and 75×120 mm.
- CUPS document printing and TSPL for a TSC TE200.
- Human confirmation, one-time tokens and idempotency keys.
- File transport for tests. Physical printing is off unless the operator turns it on.
- Example printer profiles. They are not factory defaults.

Known limits are in README.md. Versions before 1.3.0 were not published.
