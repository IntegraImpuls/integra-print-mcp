# Backup

Stop the studio and MCP units. Copy `/var/lib/integra-print` (or your `STUDIO_DATA`). That directory holds `studio.db`, uploads, user fonts and `session.key`.

Also copy `/etc/integra-print`, without publishing it. The token file is not in the data directory; the hash is in `auth.json`.

Do not put the copy in a public archive.
