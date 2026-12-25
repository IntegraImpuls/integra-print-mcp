# Install

Status of this path: the file backend is VERIFIED by the tests in this tree. A physical printer is not part of install.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
STUDIO_TRANSPORT=file STUDIO_HOST=127.0.0.1 STUDIO_PORT=8088 \
  .venv/bin/python -m studio.web
```

Do not set `STUDIO_LP` for the file backend. The MCP process is separate:

```sh
PRINT_MCP_HOST=127.0.0.1 PRINT_MCP_PORT=8092 \
PRINT_MCP_AUTH=/etc/integra-print/auth.json \
  .venv/bin/python -m integra_print_mcp
```

Page previews of an imported PDF need `pdftoppm` on `PATH`. PDF parsing itself is the in-tree `pdfguard` module.

See also [installation.md](installation.md) and [compatibility.md](compatibility.md).
