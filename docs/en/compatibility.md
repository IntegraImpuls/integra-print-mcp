# Compatibility matrix

Status words in this file are only VERIFIED, EXPERIMENTAL, PLANNED or UNSUPPORTED.

| Surface | Status | Note |
|---|---|---|
| File backend (`STUDIO_TRANSPORT=file`) | VERIFIED | Covered by the tests in this tree, including batch, import, consent refresh and physical acceptance. No printer is called. |
| MCP HTTP, 39 tools, version 1.5.0 | VERIFIED | Protocol tests against the file backend. The tool count did not change. |
| qpdf plus pdfinfo acceptance | LOCAL | In-tree tests reject active content, encryption, a hidden object, and oversized parser output. A clean JavaScript file that `qpdf --check` accepts with exit 0 is refused. Independent review of the final tree is not closed, so this row is not VERIFIED. |
| PDF preview via `pdftoppm` | VERIFIED | When `pdftoppm` is installed. The render-timeout test skips only if it is missing. |
| Linux GitHub CI | EXPERIMENTAL | Run [51670230007](https://github.com/IntegraImpuls/integra-print-mcp/actions/runs/51670230007) on `707678d`: unit tests, the secret scan and the image health check passed. The test job failed only at `pip-audit` on pillow 13.0.0 / CVE-2026-137940. Doc-link check was skipped after that failure and passed locally. The current CI exception covers only this finding and expires 2027-02-01. It is not a clean dependency audit. Pillow 13.1.0 was not on PyPI at that run date. |
| CUPS | EXPERIMENTAL | Not called by the file-backend tests. |
| USB printing | EXPERIMENTAL | Not called by the tests. |
| Network printers | EXPERIMENTAL | Not called by the tests. |
| TSPL to a physical device | EXPERIMENTAL | The file backend writes a job. A device was not part of this run. |
| Example ids `tsc-te200` and `canon-mp495` | EXPERIMENTAL | Example profiles, not a certified device list. |
| Upgrade from 1.3.0 without dropping tables | VERIFIED | New tables are added beside the 1.3.0 tables. |
| Google Drive | UNSUPPORTED | Not tested. The server does not fetch a URL. |
| ChatGPT | UNSUPPORTED | Not tested. |
| Voice | UNSUPPORTED | Not tested. |
| Other clouds | UNSUPPORTED | Not tested. |
| ERP or CRM adapters | PLANNED | Named on the roadmap. Not bundled. |
| Multi-site fleets | PLANNED | Named on the roadmap. Not bundled. |

A universal assistant can use the MCP pattern described in [mcp-connect.md](mcp-connect.md). That description is a pattern, not a completed integration test.
