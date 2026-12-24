# Candidate inventory

[sbom.spdx.json](sbom.spdx.json) covers the application and 14 resolved Python runtime dependencies checked against the Compose image on 2026-12-25. It excludes the base OS, system tools, package installer and fonts. See [third-party notices](THIRD_PARTY_NOTICES.md).

## Previous image snapshot


This file is the resolved set of the file-transport image. It is not a GitHub Release asset. The image was built on 2026-12-24 from `packaging/docker/Dockerfile` (`python:3.12-slim-bookworm`) while the tree was `53a64654e7a2e4d170c269dcae03eb1a15446516`. `requirements.txt` did not change in `707678d` or `8699cc8`.

Image id observed on that build: `sha256:71b355d187fc110bdf8573d4d6bea3cc06630696a7d9b49a69a7b4d3f305ac19`.

## Python

`pip freeze` inside that image:

| Package | Version |
| --- | --- |
| blinker | 1.9.0 |
| click | 8.5.1 |
| et_xmlfile | 2.0.0 |
| Flask | 3.1.3 |
| itsdangerous | 2.2.0 |
| Jinja2 | 3.1.6 |
| MarkupSafe | 3.0.4 |
| openpyxl | 3.1.5 |
| pillow | 13.0.0 |
| python-barcode | 0.16.1 |
| qrcode | 8.3.1 |
| segno | 1.6.6 |
| Werkzeug | 3.1.9 |
| zxing-cpp | 3.2.2 |

`pillow==13.0.0` is the only pin in `requirements.txt`. The other rows are the resolver's choice on that day. `pip-audit` reports CVE-2026-137940 for this Pillow build. The audit stays enabled. Pillow 13.1.0 was not on PyPI at the check on 2026-12-25.

## Debian packages in the image

| Package | Version |
| --- | --- |
| poppler-utils | 22.12.0-2+deb12u3 |
| qpdf | 11.3.0-1+deb12u1 |

The image does not install LibreOffice, CUPS, or a printer driver. A native Debian 13 install uses that release's qpdf (12.2.0 on the production host and on the format stand). The image and the native package are not the same qpdf build.

## What this bill does not cover

The MCP process is not started by Compose. Its Python imports are the same tree and the same requirements. System packages added by `scripts/install-debian.sh --with-office` (LibreOffice writer, calc, and impress, nogui) are not in this image.
