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
| Pillow 12.3.0 | Raster | MIT-CMU (historical PIL license, as declared in METADATA) |
| qrcode 8.3.1 | QR drawing | BSD-3-Clause |
| python-barcode 0.16.1 | Barcode drawing | MIT |
| segno 1.6.6 | Extra barcode support | BSD |
| openpyxl 3.1.5 | Spreadsheet import | MIT |
| zxing-cpp 3.2.2 | Code generation and read-back | Apache-2.0 |

These version numbers were read from installed package METADATA while preparing 1.3.0 and checked again for 1.4.1 on the Python 3.10 proof environment. `requirements.txt` states minimums, not pins. Python 3.12 resolves Pillow 13.0.0 from `pillow>=10`. Confirm the license of the version you install. `pip show` prints the declared license. `pip-audit` does not pass on either resolved Pillow: 12.3.0 has advisories fixed in 13.0.0, and 13.0.0 still matches CVE-2026-137940 with no published fix.

PDF parsing in 1.4.1 is the in-tree `studio/pdfguard.py` module. It is not a new PDF library. Poppler's `pdftoppm`, when the operator installs it, renders previews. Poppler is not vendored. Fonts stay the OFL and other files already in `static/fonts`.

## Fonts in static/fonts

| Family | Copyright holder | License |
|---|---|---|
| PT Sans, PT Serif | ParaType | SIL OFL 1.1 |
| Noto Sans | Google | SIL OFL 1.1 |
| Roboto | Google | Apache-2.0 |
| Liberation Sans, Serif, Mono | Red Hat | SIL OFL 1.1 |
| DejaVu Sans, Serif, Mono | DejaVu | DejaVu license, based on Bitstream Vera, bundling allowed |

See static/fonts/LICENSES.txt and static/fonts/OFL-1.1.txt. The OFL fonts are unmodified. Do not remove the copyright names from the font files. Do not sell the font files by themselves.

## Not included

CUPS, Gutenprint, the `bjnp` backend and other distribution packages are installed by the operator. Their binaries are not in this repository. The `tsclp` backend in `backends/cups/tsclp` is Integra Impuls code.

## Trademarks

TSC, TE200, Canon and PIXMA are trademarks of their owners. Integra Impuls is not affiliated with those companies. The names are used to identify devices that were tested.
