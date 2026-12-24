# Release notes — 1.5.0 release candidate

This candidate is not a GitHub Release. The public tag on `main` remains v1.3.0. Draft pull request #1 stays open and is not merged while `pip-audit` fails.

## What changed since 1.3.0

- The server version is 1.5.0. The catalog is still 39 tools.
- PDF acceptance uses qpdf and pdfinfo. The stored print file is the qpdf rewrite. `sha256` is the original bytes. `print_sha256` is the rewrite.
- A client can import PDF, text, Markdown, HTML, PNG, JPEG, TIFF, DOCX, XLSX, PPTX, ODT and ODS as bytes. The server does not fetch a URL. Large files can arrive in chunks.
- Office conversion runs under `prlimit` and `unshare --user --mount --net`. Configured service directories, including a non-default `STUDIO_DATA`, are hidden. A separate conversion user was not added.
- Operator printer profiles live in `printers.json`. The sample ids `tsc-te200` and `canon-mp495` are examples. Preparing a job for an unconfigured printer is refused.
- Confirmation and acceptance pages are Russian and English. The studio shell stays Russian.
- Pillow is pinned to 13.0.0. CVE-2026-137940 remains. The audit is not disabled.

## Install and upgrade

Follow [installation.md](installation.md), [upgrade.md](upgrade.md), and [SBOM.md](../../SBOM.md). A user who enables the Debian MCP unit must make `auth.json` readable by `integra-print`. Docker Compose publishes the studio on `127.0.0.1:8088` and allows the Docker bridge so that published port answers. It does not install LibreOffice and it does not start MCP.

## Known blocker

Publication waits on an official Pillow release that clears CVE-2026-137940. The product does not call ImageMath. That fact does not turn the audit green.
