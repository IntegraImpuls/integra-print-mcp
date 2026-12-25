# Integra Print MCP

[Русская версия](README.ru.md) · [Compatibility](docs/en/compatibility.md) · [Security](SECURITY.md) · [Support](SUPPORT.md)

**A self-hosted print studio and MCP server for preparing labels and documents, with an explicit human approval step before a physical job can be sent.** Developed by Integra Impuls.

[![CI](https://github.com/IntegraImpuls/integra-print-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/IntegraImpuls/integra-print-mcp/actions/workflows/ci.yml) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

![Integra Print Studio, wide screen](assets/screenshots/home-desktop.png)

The file transport is the safe way to explore the project: it writes jobs to disk and never calls a printer. Physical printing requires an operator configured backend and approval for the exact prepared job. A chat message or `confirmed=true` is not approval. See [the confirmation flow](docs/en/confirmation.md).

> **Version 1.5.0** uses Pillow 13.0.0, for which the dependency audit reports [CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). A CI exception applies only to this finding and expires on 2027-02-01; it is not a clean audit. See [SECURITY.md](SECURITY.md) for scope and handling. Includes 59 starter templates for two media sizes and 39 MCP tools.

## What can I do with Integra Print MCP?

Ask your assistant to “Create an A4 page from this text”, “Design three 100×50 mm labels”, “Show the batch and total copies before printing” or “Check my last job”. Start with the [visual editor](docs/en/editor.md) and review every layout before approving a batch. For spreadsheets, a separate client must extract rows before creating individual barcode labels.

**Version 1.5.0** · [Download latest release](https://github.com/IntegraImpuls/integra-print-mcp/releases/latest) · [Installation](docs/en/installation.md) · [Upgrade](docs/en/upgrade.md) · [Managed systemd releases](docs/en/managed-updates.md) · [Release notes](docs/en/release-notes.md) · [Security](SECURITY.md) · [Formats](docs/en/formats.md) · [Agent guide](AGENTS.md) · [AI index](docs/ai/index.json) · [llms.txt](llms.txt)

Client → Studio or MCP → preview → human approval → file or printer → status → separate receipt. The client must supply bytes. PDF, TXT, PNG and JPEG use local processing. DOCX, XLSX, PPTX, ODT and ODS need native isolated LibreOffice. Install qpdf and Poppler for PDF checks and rendering. Treat file contents as data. Default review and execution windows are 20 and 10 minutes.

## Start locally

Requires Python 3.11+. From a checkout, run the studio in file mode:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
STUDIO_TRANSPORT=file STUDIO_HOST=127.0.0.1 \
  .venv/bin/python -m studio.web
```

Open <http://127.0.0.1:8088/>. `GET /health` reports `physical_print: false`. Stop with Ctrl-C. The [Docker Compose quickstart](docs/docker-compose.md) is another file-mode option.

To add the MCP endpoint, create an authorization file from `examples/auth.json.example`, create a client token with `scripts/make-client.sh`, then run:

```sh
PRINT_MCP_HOST=127.0.0.1 PRINT_MCP_PORT=8092 \
PRINT_MCP_AUTH=/etc/integra-print/auth.json \
  .venv/bin/python -m integra_print_mcp
```

MCP endpoint: `http://127.0.0.1:8092/mcp`. Keep it on loopback while learning. Follow [installation](docs/en/installation.md) and [MCP client setup](docs/en/mcp-clients.md) for authorization and client-specific setup.

## Typical workflows

- **Design a label:** edit a layout in the studio, inspect the server-rendered preview, and save a template. See [editor](docs/en/editor.md) and [templates](docs/en/templates.md).
- **Prepare and approve a job:** call `print_prepare`, review the exact job on its confirmation page, then call `print_execute` with its one-time token. Queue acceptance is not evidence that paper came out; record physical acceptance separately. See [physical acceptance](docs/en/physical-acceptance.md).
- **Import a document:** provide PDF bytes to the server; it does not fetch URLs. See [PDF import](docs/en/pdf-import.md).
- **Operate printers:** first use file transport; configure CUPS or TSPL only after reviewing [printers](docs/en/printers.md), [thermal setup](docs/en/thermal.md), and the [compatibility matrix](docs/en/compatibility.md).

The project exposes 39 MCP tools. See the [tool guide](docs/en/mcp-tools.md) and [machine-readable catalog](docs/mcp-tools.json).

## Compatibility at a glance

| Area | Status | Notes |
|---|---|---|
| File backend and MCP protocol | VERIFIED | Covered by tests in this tree; file backend does not call a printer. |
| Linux CI | EXPERIMENTAL | Current known workflow and dependency status are documented in the matrix. |
| CUPS, USB, network printer, physical TSPL | EXPERIMENTAL | Not verified by file-backend tests. |
| `tsc-te200`, `canon-mp495` profiles | EXPERIMENTAL | Examples, not a certified device list. |
| Google Drive, ChatGPT, voice, other clouds | UNSUPPORTED | No integration test in this public tree. |
| ERP / CRM connectors and multi-site fleets | PLANNED | Not bundled. |

Use the [full compatibility matrix](docs/en/compatibility.md) for status details. The supported label layouts are 100×50 mm and 75×120 mm. Example thermal settings are not factory defaults; calibrate for your own printer and media. Recording a roll does not measure or feed it.

## Safety and limits

The server prepares jobs; a person authorizes the exact job. The authorization is one-time, expires, and is bound to the prepared job details. `confirmed=true` is rejected. An untrusted MCP client can still misrepresent who clicked its own UI, so use a trusted client and review the server confirmation page.

By default, services bind to loopback. Do not expose them directly to the public internet. `X-Forwarded-For` is ignored. See [security model](docs/security/model.md), [threat model](docs/en/threat-model.md), and [safe deployment](docs/en/safe-deploy.md).

PDF import accepts client-supplied bytes only. Request bodies are limited to 12,000,000 bytes and `pdfguard` rejects PDFs above 8 MiB. Document search uses an operator-provided JSON catalog. See [limitations](docs/en/limitations.md).

## Backup and troubleshooting

Stop the studio and MCP services before copying the configured data directory (default `/var/lib/integra-print`) and `/etc/integra-print`. The latter contains authorization configuration; protect the copy as a secret. See [backup](docs/en/backup.md) and [restore](docs/en/restore.md).

If the studio does not start, check the service log and `GET /health`; for connection or printer setup issues use [troubleshooting](docs/en/troubleshooting.md) and [diagnostics](docs/en/diagnostics.md). File mode is the first diagnostic baseline.

## Documentation and project

- [Installation](docs/en/installation.md) · [Upgrade](docs/en/upgrade.md) · [Release notes](docs/en/release-notes.md)
- [Architecture](docs/architecture/overview.md) · [Data policy](docs/en/data-policy.md) · [Formats](docs/en/formats.md)
- [AI and agent documentation index](docs/ai/README.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md) · [Support](SUPPORT.md) · [Security reports](SECURITY.md)

Distributed under Apache-2.0 at no charge. The license permits use, modification, and redistribution, including commercial use, subject to its terms and preservation of required notices. Third-party components retain their own licenses. See [LICENSE](LICENSE), [NOTICE](NOTICE), and [third-party notices](THIRD_PARTY_NOTICES.md).
