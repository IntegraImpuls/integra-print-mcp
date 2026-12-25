# Changelog

## 1.5.0

- Retains 59 starter templates across two media sizes and the existing 39 MCP tools.
- Adds qpdf and pdfinfo structural checks for imported PDFs, separate original and print hashes, client-byte document import, chunked transfer, operator printer profiles, and English/Russian confirmation pages.
- Keeps the file backend as the non-printing evaluation path. Physical printer transports remain subject to the compatibility matrix and operator configuration.
- Pillow is pinned to 13.0.0. `pip-audit` reports [CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). The CI exception applies only to this finding and expires 2027-02-01; it is not a clean audit. Source search found no `PIL.ImageMath` call in the product, which does not clear the dependency finding.
- Optimized TSPL bitmap packing and decoding with Pillow. On the paired file-only preparation benchmark, median time was 2539 ms versus 130 ms (about 19.5×). See the release notes for the run scope and limits; no mechanical printing was performed.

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
