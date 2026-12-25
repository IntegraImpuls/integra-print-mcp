# Compatibility matrix

Status words in this file are only VERIFIED, EXPERIMENTAL, PLANNED or UNSUPPORTED.

| Surface | Status | Note |
|---|---|---|
| File backend (`STUDIO_TRANSPORT=file`) | VERIFIED | Covered by the tests in this tree, including batch, import, consent refresh and physical acceptance. No printer is called. |
| MCP HTTP, 39 tools, version 1.5.0 | VERIFIED | Protocol tests against the file backend. The tool count did not change. |
| qpdf plus pdfinfo acceptance | LOCAL | In-tree tests reject active content, encryption, a hidden object, and oversized parser output. A clean JavaScript file that `qpdf --check` accepts with exit 0 is refused. Independent review of the final tree is not closed, so this row is not VERIFIED. |
| PDF preview via `pdftoppm` | VERIFIED | When `pdftoppm` is installed. The render-timeout test skips only if it is missing. |
| GitHub CI | VERIFIED | [Workflow](https://github.com/IntegraImpuls/integra-print-mcp/actions/workflows/ci.yml) tests native installation, Compose and integrity. Review the [open audit finding](../../SECURITY.md) separately. |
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

Debian 13 amd64, file transport. The default client sees 37 tools. Grant templates.write to a trusted editor to expose template_create and template_update (39 total). ARM64 and Raspberry Pi have not been tested.
