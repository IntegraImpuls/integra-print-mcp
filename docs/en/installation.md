# Installation

File transport first. Physical printing is a later, explicit step.

```sh
git clone https://github.com/IntegraImpuls/integra-print-mcp.git
cd integra-print-mcp
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
STUDIO_TRANSPORT=file STUDIO_HOST=127.0.0.1 .venv/bin/python -m studio.web
```

`GET http://127.0.0.1:8088/health` returns `"physical_print": false`.

Pillow stays pinned to 13.0.0. `pip-audit` reports CVE-2026-137940 until 13.1.0 is published on PyPI. The crash is in ImageMath, which this product does not call. The audit is not disabled. Waiting for that upstream release is the chosen fix. Removing Pillow would also remove barcode drawing, page preview and image import. An unreleased private wheel is not a fix.

On Debian, `scripts/install-debian.sh` installs qpdf, Poppler and the loopback file-transport unit. `--with-office` also installs LibreOffice for local conversion. The script does not enable a physical printer.

`packaging/docker/compose.yml` builds the same file-transport image and publishes it only on `127.0.0.1:8088`.

Create `/etc/integra-print/auth.json` from `examples/auth.json.example` and a token from `scripts/make-client.sh`. Mode 600. Then:

```sh
PRINT_MCP_HOST=127.0.0.1 PRINT_MCP_AUTH=/etc/integra-print/auth.json \
  .venv/bin/python -m integra_print_mcp
```

The endpoint is `http://127.0.0.1:8092/mcp`.

Other pages: [Debian](debian.md), [a Linux server](linux-server.md), [a virtual machine](virtual-machine.md), [LXC](lxc.md), [CUPS](cups.md), [USB](usb.md), [a network printer](network-printer.md), [thermal setup](thermal.md), [formats](formats.md), [the editor](editor.md), [templates](templates.md), [documents](documents.md), [MCP clients](mcp-clients.md), [authorization](authorization.md), [remote access](remote-access.md), [backup](backup.md), [restore](restore.md), [upgrade](upgrade.md), [diagnostics](diagnostics.md).
