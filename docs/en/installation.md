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

`PRINT_CONSENT_TTL_MINUTES` defaults to 20 and is clamped to 5–30. `PRINT_EXECUTE_GRACE_MINUTES` defaults to 10 and is clamped to 1–30. Put them in `/etc/integra-print/studio.env` only when you need a different window. An invalid value falls back to the default.

Pillow stays pinned to 13.0.0. `pip-audit` reports CVE-2026-137940 until 13.1.0 is published on PyPI. The crash is in ImageMath, which this product does not call. The audit is not disabled. Waiting for that upstream release is the chosen fix. Removing Pillow would also remove barcode drawing, page preview and image import. An unreleased private wheel is not a fix.

On Debian, `scripts/install-debian.sh` installs qpdf, Poppler and the loopback file-transport unit. `--with-office` also installs LibreOffice for local conversion. Conversion runs only under `prlimit` and `unshare --user --mount --net`. Before `soffice` starts, the mount namespace hides the configured `STUDIO_DATA` directory, including a non-default path such as the Docker data directory, plus the install tree, `/etc/integra-print` when that directory exists, and `/home` and `/root`. It does not hide `/`, `/tmp`, or the conversion directory. Paths come from the service configuration, not from the document name. If a configured service directory cannot be hidden, or the namespace cannot be built, the office file is refused and `soffice` is not started. A separate conversion user was not added: the service account cannot change uid without a new setuid helper. `/etc/integra-print` stays root-owned. The script does not enable a physical printer.

`packaging/docker/compose.yml` builds the file-transport image and publishes the studio only on `127.0.0.1:8088`. The container listens on all of its own interfaces because Docker's proxy is the TCP peer. The compose file therefore sets `INTEGRA_PRINT_ALLOW=172.16.0.0/12` for that bridge. The host port stays on loopback, so a LAN client still cannot open it. The image installs qpdf and Poppler. It does not install LibreOffice, so office conversion is not available inside that container. The compose file does not start the MCP process. Start that process with the command below, on the host or in a second service you add yourself.

Create `/etc/integra-print/auth.json` from `examples/auth.json.example` and a token from `scripts/make-client.sh`. The example omits `templates.write` on purpose. The nine scope names are in [the security model](../security/model.md).

The Debian unit runs as user `integra-print`. A root-owned mode 600 file is not readable by that user, and the unit then closes the connection. After you write the file for the unit:

```sh
chown root:integra-print /etc/integra-print/auth.json
chmod 640 /etc/integra-print/auth.json
systemctl enable --now integra-print-mcp.service
```

Mode 600 is correct when the same user that owns the file starts the process, including the foreground command below. [debian.md](debian.md) gives `/etc/integra-print` to `integra-print`, and then mode 600 works for the unit as well.

Then:

```sh
PRINT_MCP_HOST=127.0.0.1 PRINT_MCP_AUTH=/etc/integra-print/auth.json \
  .venv/bin/python -m integra_print_mcp
```

The endpoint is `http://127.0.0.1:8092/mcp`.

Other pages: [Debian](debian.md), [a Linux server](linux-server.md), [a virtual machine](virtual-machine.md), [LXC](lxc.md), [CUPS](cups.md), [USB](usb.md), [a network printer](network-printer.md), [thermal setup](thermal.md), [formats](formats.md), [the editor](editor.md), [templates](templates.md), [documents](documents.md), [MCP clients](mcp-clients.md), [authorization](authorization.md), [remote access](remote-access.md), [backup](backup.md), [restore](restore.md), [upgrade](upgrade.md), [diagnostics](diagnostics.md).
