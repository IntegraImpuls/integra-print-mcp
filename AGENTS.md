# Repository guidance for coding agents

This project is distributed under Apache-2.0 at no charge; read LICENSE and THIRD_PARTY_NOTICES.md before changing or redistributing bundled components. Version 1.5.0 uses Pillow 13.0.0, which matches [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). The CI exception is limited to this finding and expires 2027-02-01. It is not a clean audit. Source search confirms the product does not call `PIL.ImageMath`; do not present that as resolving the advisory. See SECURITY.md for current security status.


- Read `README.md`, `CONTRIBUTING.md`, `SECURITY.md`, and the relevant documentation before changing behavior.
- Use file transport for development and verification. Do not send jobs to physical printers during routine checks.
- Preserve the human approval gate: `confirmed=true` must not authorize execution. A queue acknowledgement is not proof of paper output.
- Keep services loopback-bound by default. Do not add a default password or weaken client authorization.
- Do not claim support for hardware or integrations based on sample configuration; use the status labels in `docs/en/compatibility.md`.
- Keep tokens, private addresses, customer documents, and confirmation codes out of source, logs, examples, and public reports.
- When changing MCP tools, update the source schema and generated catalog/reference together.
- Run only checks relevant to the change, and state what was and was not verified. Do not test against a physical printer.
- Follow Apache-2.0 and update third-party notices when adding dependencies or bundled assets.
- For optional systemd deployments using managed release directories, follow [managed releases](docs/en/managed-updates.md). The admin CLI is a separate deployment supplement, not part of the `v1.5.0` release archive.

## Build, run and verify

Studio (`studio/web.py`) and MCP (`integra_print_mcp/server.py`) share SQLite and spool files under STUDIO_DATA. Dispatch lives in `studio/mcpapi.py`, batch and import in `studio/enhance.py`, raster generation in `engine/`. Keep integrations outside this boundary.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export STUDIO_TRANSPORT=file STUDIO_DATA="$(mktemp -d)"
.venv/bin/python -m studio.web
# In a separate shell with the same environment and PRINT_MCP_AUTH
.venv/bin/python -m integra_print_mcp
docker build -f packaging/docker/Dockerfile -t integra-print:local .
.venv/bin/python -m compileall -q studio integra_print_mcp engine
for test in tests/test_*.py scripts/smoke_file_backend.py scripts/check_doc_links.py scripts/check_ai_index.py; do .venv/bin/python "$test" || exit 1; done
```

Install qpdf and Poppler first. File acceptance retains the spool and never proves paper output. Use temporary data only. Preserve tool names, error contracts, stored approvals and unknown-delivery states. Additive migrations in studio/store.py must survive a second startup and an existing database. Back up before migration and test rollback. After schema edits run scripts/build_mcp_catalog.py and scripts/check_ai_index.py --write, inspect the diff, update both languages and review the raw pip-audit result and pass the documented CI release policy. See [agent index](docs/ai/README.md).
