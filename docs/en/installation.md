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

Pillow stays pinned to 13.0.0. `pip-audit` reports [CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). The reviewed product code does not call `PIL.ImageMath`. A CI exception is limited to this finding and expires 2027-02-01; this is not a clean dependency audit. See [SECURITY.md](../../SECURITY.md). Removing Pillow would also remove barcode drawing, page preview and image import.

On Debian, `scripts/install-debian.sh` installs qpdf, Poppler and the loopback file-transport unit. `--with-office` also installs LibreOffice for local conversion. Conversion runs only under `prlimit` and `unshare --user --mount --net`. Before `soffice` starts, the mount namespace hides the configured `STUDIO_DATA` directory, including a non-default path such as the Docker data directory, plus the install tree, `/etc/integra-print` when that directory exists, and `/home` and `/root`. It does not hide `/`, `/tmp`, or the conversion directory. Paths come from the service configuration, not from the document name. If a configured service directory cannot be hidden, or the namespace cannot be built, the office file is refused and `soffice` is not started. A separate conversion user was not added: the service account cannot change uid without a new setuid helper. `/etc/integra-print` stays root-owned. The script does not enable a physical printer.

[Docker Compose](../docker-compose.md) · [Debian](debian.md)

Run from a trusted checkout on a fresh Debian host. Omit --with-office for a smaller installation. Both services use file transport and share /var/lib/integra-print. Move the initial token to your password manager and remove the bootstrap copy. A repeat install preserves auth.json, fixes its mode to root:integra-print 0640 and does not rotate the token. Back up data and configuration before upgrades. Restart both units after updating idle services.

Manual foreground launch with an existing readable auth.json

```sh
PRINT_MCP_HOST=127.0.0.1 PRINT_MCP_AUTH=/etc/integra-print/auth.json \
  .venv/bin/python -m integra_print_mcp
```

The endpoint is `http://127.0.0.1:8092/mcp`.

Other pages: [Debian](debian.md), [a Linux server](linux-server.md), [a virtual machine](virtual-machine.md), [LXC](lxc.md), [CUPS](cups.md), [USB](usb.md), [a network printer](network-printer.md), [thermal setup](thermal.md), [formats](formats.md), [the editor](editor.md), [templates](templates.md), [documents](documents.md), [MCP clients](mcp-clients.md), [authorization](authorization.md), [remote access](remote-access.md), [backup](backup.md), [restore](restore.md), [upgrade](upgrade.md), [diagnostics](diagnostics.md).
