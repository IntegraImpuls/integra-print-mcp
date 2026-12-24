# Docker Compose: Studio and MCP

This stack runs Studio and the MCP HTTP server in file transport. Both host ports bind to `127.0.0.1`; the MCP endpoint requires a bearer token. Data lives in the named `integra-print-data` volume and is shared by the two services. The containers have no USB device mapping and do not send work to a printer. Keep office conversion on the native Office installation; this image does not include LibreOffice.

## Configure MCP authentication

Create an auth file outside the repository. Generate a client token with `scripts/make-client.sh`, then add its SHA-256 to a copy of `examples/auth.json.example` as `clients[0].sha256`. Keep the printed token outside the auth file and repository. The MCP container runs as UID 10001, so make that UID the owner and grant owner read only:

```sh
sudo chown 10001:10001 /absolute/path/auth.json
sudo chmod 400 /absolute/path/auth.json
```

Compose mounts the file as a read-only secret at `/run/integra-print/auth.json` in MCP. The file contains token hashes, not bearer tokens.

Set `PRINT_MCP_AUTH_FILE` to the absolute path of that existing file and start the services from the repository's `public` directory:

```sh
export PRINT_MCP_AUTH_FILE=/absolute/path/auth.json
docker compose -f packaging/docker/compose.yml up -d --build
```

Studio is at `http://127.0.0.1:8088`; MCP is at `http://127.0.0.1:8092/mcp`. Configure an MCP client with that endpoint and the generated bearer token. Do not bind these services to `0.0.0.0` or publish them on a LAN without a separately configured authenticated TLS proxy.

## Verify the running stack

Provide the matching token to the smoke script. It checks the Studio health response, verifies file transport and `physical_print=false`, confirms MCP rejects a request without a token, and initializes MCP with the supplied token.

```sh
export PRINT_MCP_TOKEN='token shown by scripts/make-client.sh'
scripts/docker-compose-smoke.sh
```

The smoke script uses the Compose project name `integra-print` by default. Override it with `COMPOSE_PROJECT_NAME` when you need an isolated instance. The script leaves the stack running. Stop the default project with `docker compose -p integra-print -f packaging/docker/compose.yml down`. To remove that project's persistent data volume too, add `-v`; that deletes Studio data.

The named volume mounts at `/var/lib/integra-print`, which is the configured `STUDIO_DATA` in both containers. The image prepares this directory for UID 10001 (`integra`) so a fresh volume is writable by the non-root services. It contains the database, uploads, fonts and session key. Back it up while both services are stopped. The auth file is separate and must also be backed up securely.
