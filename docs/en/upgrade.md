# Upgrade

Keep the data directory. Replace the code. Recreate the virtualenv and install `requirements.txt`. Restart the two units. From 1.3.0 to 1.4.1, see [upgrade-from-1.3.0.md](upgrade-from-1.3.0.md). New tables are added by the existing database opener. Old tables are not dropped.

Read the changelog. Refresh MCP clients, because the server does not announce tool-list changes.

Do not copy a new `auth.json` over the live one unless you mean to rotate tokens.
