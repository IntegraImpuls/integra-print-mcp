# Contributing

Developed by Integra Impuls.

## Reports

Use the bug or feature template. Do not paste tokens, private addresses,
customer documents or print-confirmation codes.

## Changes

- Run the test scripts in `tests/` with `STUDIO_TRANSPORT=file`. Do not point tests at a physical printer.
- Keep `confirmed=true` unable to print.
- Do not add a default password.
- Do not bind to every interface unless the operator sets the host.
- Document a new MCP tool in the same change as the schema. The tool reference is generated from `tool_schema()`.
- Add third-party notices when you add a dependency or a font.

## Reviews

A pull request needs a description of the behavior, the tests you ran, and any physical device you did not test.
