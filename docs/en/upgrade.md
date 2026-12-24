# Upgrade

Keep the data directory. Replace the code. Recreate the virtualenv and install `requirements.txt`. Restart the two units. From 1.3.0 to the 1.5.0 candidate, see [upgrade-from-1.3.0.md](upgrade-from-1.3.0.md). 1.4.1 was not published. New tables are added by the existing database opener. Old tables are not dropped.

Read the changelog. Refresh MCP clients, because the server does not announce tool-list changes.

Do not copy a new `auth.json` over the live one unless you mean to rotate tokens.
