# Compatibility matrix

Status words in this file are only VERIFIED, EXPERIMENTAL, PLANNED or UNSUPPORTED.

| Surface | Status | Note |
|---|---|---|
| File backend (`STUDIO_TRANSPORT=file`) | VERIFIED | Covered by the tests in this tree, including batch, import, consent refresh and physical acceptance. No printer is called. |
| MCP HTTP, 39 tools, version 1.4.1 | VERIFIED | Protocol tests against the file backend. |
| `pdfguard` structural filter | VERIFIED | In-tree tests cover the known structural cases, including an object hidden in a declared stream. No third-party PDF parser and no penetration test. |
| PDF preview via `pdftoppm` | VERIFIED | When `pdftoppm` is installed. The render-timeout test skips only if it is missing. |
| Linux GitHub CI | EXPERIMENTAL | The workflow is in the tree. This candidate was not pushed, so GitHub has not run it. The dependency-audit step runs `pip-audit` and does not skip. On the Python 3.10 proof install it fails on Pillow 12.3.0. On Python 3.12, which the workflow selects, it resolves Pillow 13.0.0 and still fails on CVE-2026-137940, which has no published fix. |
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
