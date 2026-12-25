# Release inventory 1.5.0

[sbom.spdx.json](sbom.spdx.json) covers the application and 14 Python runtime packages locked in [requirements.txt](requirements.txt). The CI dependency policy checks the audited package names and versions against this list. The [open Pillow finding](SECURITY.md) remains in the raw audit.

Compose runs both Studio and MCP. The Python inventory excludes the base OS, package installer, qpdf, Poppler, host printer drivers, optional native LibreOffice and [fonts](static/fonts/LICENSES.txt). Keep [third-party notices](THIRD_PARTY_NOTICES.md) with redistributed copies. For the actual Debian package inventory use `dpkg-query -W` on your host or inside your built image. System versions vary with the Debian update channel.
