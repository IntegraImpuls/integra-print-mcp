# Security policy

Integra Print MCP 1.5.0 is a trusted-network service. It is not safe to publish on the open internet as shipped. 1.4.1 was not published.

## Report

Use a private GitHub security advisory on this repository. Do not open a public issue for an unfixed vulnerability. Do not include a live token, a database, or a customer document.

## What the server does

- Stores bearer tokens as SHA-256 only.
- Ignores `X-Forwarded-For`.
- Allows loopback until `INTEGRA_PRINT_ALLOW` lists extra CIDRs.
- Rejects `confirmed=true` and a confirmation phrase passed as a tool argument.
- Limits an MCP HTTP body to 12000000 bytes. `pdfguard` still rejects PDF bytes above 8 MiB.
- `print_physical_confirm` only returns a page URL. It does not set `owner_verified`. The human types the acceptance phrase on that page.
- Binds a print token to the payload hash, revision, printer, media, copies and client.
- Expires the token and refuses a second use.
- Voids unused tokens when the layout changes or the recorded roll no longer matches.
- Refuses a roll change while a TE200 queue has a job. It does not cancel that job.

## What the server does not do

- It does not prove, cryptographically, that a human pressed a button inside an MCP client. Elicitation is a client dialog. A trusted client can still send the acceptance the server expects.
- It does not authenticate the web UI with a password in this release.
- It does not measure the label gap. `media_set` records what the operator said.
- The dependency audit does not pass. `pip-audit` reports Pillow advisories. Pillow 13.0.0 is the newest release on PyPI at preparation time, and CVE-2026-137940 has no published fix. CI runs that audit and fails closed.

## Supported use

Run the services on localhost or on a network you trust. Terminate TLS and authentication in your own proxy if people connect from outside that network. Do not put production tokens in GitHub Actions.
