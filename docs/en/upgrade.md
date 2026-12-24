# Upgrade

Keep the data directory. Replace the code under `/opt/integra-print`. Recreate the virtualenv and install `requirements.txt`. Restart the two units.

Read the changelog. Refresh MCP clients, because the server does not announce tool-list changes.

Do not copy a new `auth.json` over the live one unless you mean to rotate tokens.
