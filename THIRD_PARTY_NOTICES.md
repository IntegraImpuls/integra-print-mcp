# Third-party notices

Integra Impuls did not relicense these components. They stay under their own terms.

## Python packages

Installed from PyPI, not vendored:

| Package | Role | License declared by the package |
|---|---|---|
| Flask 3.1.3 | HTTP studio | BSD-3-Clause |
| Werkzeug 3.1.9 | Flask dependency | BSD-3-Clause |
| Jinja2 3.1.6 | Flask dependency | BSD |
| itsdangerous 2.2.0 | Flask dependency | BSD |
| click 8.5.1 | Flask dependency | BSD-3-Clause |
| MarkupSafe 3.0.4 | Flask dependency | BSD-3-Clause |
| Pillow 13.0.0 | Raster | MIT-CMU (historical PIL license, as declared in METADATA) |
| qrcode 8.3.1 | QR drawing | BSD-3-Clause |
| python-barcode 0.16.1 | Barcode drawing | MIT |
| segno 1.6.6 | Extra barcode support | BSD |
| openpyxl 3.1.5 | Spreadsheet import | MIT |
| zxing-cpp 3.2.2 | Code generation and read-back | Apache-2.0 |

The versions above are the resolved Python runtime inventory recorded for the 1.5.0 file-transport image; see [SBOM.md](SBOM.md) for scope and exclusions. `requirements.txt` locks all 14 Python runtime packages including Pillow 13.0.0. Confirm the license metadata for versions you install. `pip-audit` reports [CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) against Pillow 13.0.0. The CI exception is limited to this finding and expires 2027-02-01; it is not a clean audit. Source search found no `PIL.ImageMath` call in this product, but the upstream dependency advisory remains open.

PDF acceptance in 1.5.0 uses the operator-installed qpdf and Poppler tools; neither is vendored. The in-tree `studio/pdfguard.py` remains a name-level helper, not a full PDF parser. Fonts stay under the licenses documented in `static/fonts/LICENSES.txt`.

## Fonts in static/fonts

| Family | Copyright holder | License |
|---|---|---|
| PT Sans, PT Serif | ParaType | SIL OFL 1.1 |
| Noto Sans | Google | SIL OFL 1.1 |
| Roboto | Google | Apache-2.0 |
| Liberation Sans, Sans Narrow, Serif, Mono | Red Hat and Oracle | [GPLv2 with Liberation exceptions](static/fonts/LIBERATION-LICENSE.txt) |
| DejaVu Sans, Serif, Mono | DejaVu | DejaVu license, based on Bitstream Vera, bundling allowed |

See [font notices and corresponding source](static/fonts/LICENSES.txt), [GPLv2](static/fonts/GPL-2.txt) and static/fonts/OFL-1.1.txt. The OFL fonts are unmodified. Do not remove the copyright names from the font files. Do not sell the font files by themselves.

## Not included

CUPS, Gutenprint, the `bjnp` backend and other distribution packages are installed by the operator. Their binaries are not in this repository. The `tsclp` backend in `backends/cups/tsclp` is Integra Impuls code.

## Trademarks

TSC, TE200, Canon and PIXMA are trademarks of their owners. Integra Impuls is not affiliated with those companies. The names are used to identify devices that were tested.
