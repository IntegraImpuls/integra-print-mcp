# Integra Print MCP

[Русская версия](README.ru.md)

**Integra Print MCP — an open-source, self-hosted printing platform that enables AI assistants to design labels, manage printers, prepare documents and securely execute physical print jobs through the Model Context Protocol.**

Developed by Integra Impuls.

The server prepares a job. A person approves that exact job. Only then can the job be sent to a printer. A chat reply, and the argument `confirmed=true`, do not authorize printing.

![Integra Print Studio, file-transport demo, wide screen](assets/screenshots/home-desktop.png)

![Integra Print Studio, narrow browser window](assets/screenshots/home-narrow.png)

![Label editor, wide screen](assets/screenshots/editor-desktop.png)

The narrow editor capture is [editor-narrow.png](assets/screenshots/editor-narrow.png). These images were taken in a desktop browser, including a narrow viewport. They are not photographs of a phone.

## What it is for

An assistant can lay out a thermal label, preview the server raster, and prepare a CUPS document. It cannot grant itself permission to print. Permission is a one-time token bound to the layout revision, the payload hash, the printer, the media, the copy count and the client. The token expires, and it cannot be reused.

## What you can do

- Design 100×50 mm and 75×120 mm labels in the browser. The screen is a preview. The print master is the server raster.
- Store shared templates and fill variables without opening the editor.
- Place text, QR, barcodes and logos. The server fits text and checks that codes read back.
- Generate TSPL for a TSC TE200, including a BITMAP of the server raster.
- Print an A4 page through a CUPS queue. Black-and-white output was verified on one Canon PIXMA MP495. Color is not a verified feature.
- Talk to the same operations through 39 MCP tools.
- Record which roll is installed. Choosing a layout size does not change that record. The record is not a sensor reading.
- Keep a file-transport mode that writes jobs to disk and never calls a printer.

## Architecture

```mermaid
flowchart LR
  assistant[AI assistant]
  client[MCP client]
  mcp[Integra Print MCP]
  gate[Authorization and preparation]
  human[Human approval]
  studio[Print Studio and rendering]
  backend[Print backend]
  cups[CUPS or TSPL]
  printer[Physical printer]
  assistant --> client --> mcp --> gate --> human --> studio --> backend --> cups --> printer
```

The MCP process checks the client, the peer address and the scope. Label decisions, raster and TSPL live in the studio library, which the web UI uses as well. See [docs/architecture/overview.md](docs/architecture/overview.md).

## Printers and media

| Item | Status |
|---|---|
| File backend in this tree | VERIFIED |
| Example profiles `tsc-te200` and `canon-mp495` | EXPERIMENTAL. They are examples, not a certified device list. |
| CUPS, USB, network printers, TSPL | EXPERIMENTAL |
| Linux GitHub CI | EXPERIMENTAL until a public workflow run exists |
| Google Drive, ChatGPT, voice, other clouds | UNSUPPORTED. Not tested in this public tree. |

SPEED, DENSITY and SHIFT shipped for the two label sizes are example profiles from one calibrated TE200. They are not factory defaults. Calibrate your own roll. A recorded roll, a layout size, a gap-sensor measurement and a calibration are four different things. `media_set` changes only the recorded roll. It does not feed paper and it does not print.

Factory comparison values remain SPEED 5, DENSITY 8, SHIFT 0,0. The example 100×50 profile is SPEED 4, DENSITY 8, SHIFT −9,17. The example 75×120 profile is SPEED 4, DENSITY 8, SHIFT 0,0.

## Requirements

- Linux for a print server. Debian 13 or Ubuntu 24.04 is the documented path. A VM or an LXC container is fine when the administrator passes through the USB device or the network printer on purpose.
- Python 3.10 or newer.
- CUPS, when you enable physical printing.
- The `tsclp` backend in this repository, for raw TSPL to a usblp node. It is a small Python program. It does not use libusb.
- Gutenprint, or another CUPS driver you choose, for a raster or PDF printer. Those packages are installed from your distribution. They are not vendored here.

## Quick start

File transport. Nothing is sent to a printer.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
STUDIO_TRANSPORT=file STUDIO_HOST=127.0.0.1 STUDIO_PORT=8088 \
  .venv/bin/python -m studio.web
```

Open `http://127.0.0.1:8088/`. The health check is `GET /health`. `physical_print` is false until you set `STUDIO_TRANSPORT=cups` and point `STUDIO_LP` at your `lp`.

The MCP endpoint stays on loopback until you set `INTEGRA_PRINT_ALLOW`:

```sh
PRINT_MCP_HOST=127.0.0.1 PRINT_MCP_PORT=8092 \
PRINT_MCP_AUTH=/etc/integra-print/auth.json \
  .venv/bin/python -m integra_print_mcp
```

Create a client token with [scripts/make-client.sh](scripts/make-client.sh). The server stores only the SHA-256 of the token. Scopes are listed in [docs/security/model.md](docs/security/model.md).

## Confirmation

1. `print_prepare` checks the layout, the recorded roll and the copy count. It returns a one-time token and, for a label, a browser page.
2. The person opens that page and confirms that job. A client that supports MCP elicitation can show its own card. The card is a client feature. This server cannot prove, by cryptography, that a human pressed a button inside an untrusted client.
3. `print_execute` accepts the token. `confirmed=true`, a pasted phrase, or a sentence in the chat is rejected.
4. The queue accepting a job is not proof that paper came out. `paper_out_confirmed` is true only after the installation records the operator's later acceptance.

Details: [docs/security/model.md](docs/security/model.md) and [docs/en/confirmation.md](docs/en/confirmation.md).

## Security

The studio has no password in this release. The trust boundary is the TCP peer. `X-Forwarded-For` is ignored. The default allowlist is loopback. Putting the service on the public internet is not a supported deployment. Put it on a trusted network, or behind a reverse proxy that performs your own authentication, and set `INTEGRA_PRINT_ALLOW` to that proxy's hop only if you accept that trust.

Tokens, keys and production databases do not belong in git. See [SECURITY.md](SECURITY.md).

## Limits

- Two label sizes are implemented: 100×50 mm and 75×120 mm.
- Document search reads a JSON catalog you provide. Unless `PRINT_MCP_ALLOW_REAL=1`, only entries marked `"synthetic": true` are visible. A caller import keeps `synthetic` true for that reason and adds `source` `client_bytes`. The flag is not renamed.
- PDF import accepts client bytes only. The MCP body limit is 12000000 bytes. `pdfguard` rejects a PDF larger than 8 MiB. The server does not fetch a URL.
- External ERP connectors and multi-site fleets are not in 1.5.0. See [ROADMAP.md](ROADMAP.md).
- PNG preview inside a chat client depends on that client. The exact server raster is on the confirmation page.
- There is no claim of a partnership with OpenAI, TSC, Canon or any other vendor.

## Documentation

- [Installation](docs/en/installation.md)
- [Release notes](docs/en/release-notes.md)
- [SBOM](SBOM.md)
- [Limitations](docs/en/limitations.md)
- [Install guide](docs/en/install.md)
- [Upgrade from 1.3.0](docs/en/upgrade-from-1.3.0.md)
- [MCP connect](docs/en/mcp-connect.md)
- [Printers](docs/en/printers.md)
- [Safe deploy](docs/en/safe-deploy.md)
- [Batch](docs/en/batch.md)
- [PDF import](docs/en/pdf-import.md)
- [Physical acceptance](docs/en/physical-acceptance.md)
- [Troubleshooting](docs/en/troubleshooting.md)
- [Threat model](docs/en/threat-model.md)
- [Data policy](docs/en/data-policy.md)
- [Compatibility matrix](docs/en/compatibility.md)
- [MCP tools](docs/en/mcp-tools.md)
- [Machine-readable tools](docs/mcp-tools.json)
- [Architecture](docs/architecture/overview.md)
- [Security model](docs/security/model.md)
- [Troubleshooting](docs/en/diagnostics.md)
- [Русская документация](docs/ru/installation.md)

## License

Apache License 2.0. See [LICENSE](LICENSE), [NOTICE](NOTICE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Participating

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md). Report vulnerabilities through the process in [SECURITY.md](SECURITY.md), not in a public issue.
