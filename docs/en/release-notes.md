# Release notes — 1.5.0

The dependency audit reports [CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) for Pillow 13.0.0. A CI exception covers only this finding and expires 2027-02-01; this is not a clean audit. See [SECURITY.md](../../SECURITY.md) for scope and handling. This project is distributed at no charge under Apache-2.0; third-party components keep their own licenses.

## What changed since 1.3.0

- The starter set contains 59 templates across two media sizes. The MCP catalog remains at 39 tools.
- PDF acceptance uses qpdf and pdfinfo. The stored print file is the qpdf rewrite. `sha256` identifies original bytes; `print_sha256` identifies the rewrite.
- Clients can submit bytes for PDF, text, Markdown, HTML, PNG, JPEG, TIFF, DOCX, XLSX, PPTX, ODT, and ODS. The server does not fetch document URLs. Large files can be sent in chunks.
- Office conversion runs under `prlimit` and `unshare --user --mount --net`; configured service directories, including a non-default `STUDIO_DATA`, are hidden.
- Operator printer profiles live in `printers.json`. Sample ids `tsc-te200` and `canon-mp495` are examples. Preparing a job for an unconfigured printer is refused.
- Confirmation and physical acceptance pages are available in English and Russian. The studio shell remains Russian.

## Distribution and dependencies

Apache-2.0 permits use, modification, and redistribution, including commercial use, subject to its terms and required notices. See [LICENSE](../../LICENSE), [NOTICE](../../NOTICE), [third-party notices](../../THIRD_PARTY_NOTICES.md), and the [SBOM](../../SBOM.md).

Pillow is pinned to 13.0.0. The product source does not call `PIL.ImageMath` (confirmed by source search); nevertheless, the upstream dependency finding remains open. The CI exception covers only this finding and expires 2027-02-01; it does not make the audit clean.

## Performance

A paired preparation benchmark ran on Debian x86_64 with 2 logical CPUs and 2 GiB RAM. It used the file-only API, 8 layouts, and 48 copies; each version ran three times in alternating order. Median preparation time was 2539 ms versus 130 ms, approximately 19.5× faster. This measured job preparation only; no mechanical printing was performed.

The TSPL encoder and decoder now use Pillow’s packed rows. [Install](installation.md) · [Upgrade](upgrade.md) · [Limitations](limitations.md) · [Compatibility](compatibility.md)
