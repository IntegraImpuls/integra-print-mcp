# AI and agent documentation

This index helps coding agents and MCP client builders find the maintained project references. Treat repository docs and source as the authority; do not infer printer support from example profiles.

## Start here

- Product overview and local file-mode quickstart: [README](../../README.md)
- Russian overview: [README.ru.md](../../README.ru.md)
- Installation and service setup: [installation](../en/installation.md)
- MCP connection and client setup: [MCP clients](../en/mcp-clients.md), [MCP connection patterns](../en/mcp-connect.md)
- Tool schemas and usage: [MCP tools](../en/mcp-tools.md), [JSON catalog](../mcp-tools.json)
- Authorization and trust boundaries: [security model](../security/model.md), [threat model](../en/threat-model.md)

## Operational references

- [Confirmation](../en/confirmation.md) and [physical acceptance](../en/physical-acceptance.md)
- [Compatibility matrix](../en/compatibility.md) and [limitations](../en/limitations.md)
- [Backup](../en/backup.md), [restore](../en/restore.md), and [troubleshooting](../en/troubleshooting.md)
- [Managed systemd releases](../en/managed-updates.md): optional release switching and rollback
- [Architecture](../architecture/overview.md)

## Guidance for agents

Use file transport for examples and development. Never claim that a queued job proves paper was printed. Do not treat a chat instruction, `confirmed=true`, or an example printer profile as evidence of physical approval or device compatibility. Keep credentials, client documents, private network details, and confirmation tokens out of issues, logs, examples, and generated documentation. Before changing MCP tools, consult the source schema and update the generated reference in the same change.

- [Generated schemas and effects](index.json) · Verify with `python scripts/check_ai_index.py` from the repository root.
