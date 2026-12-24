# Security model

## Scopes

| Scope | Tools |
|---|---|
| `printers.read` | `printers_list`, `printer_status`, `printer_capabilities`, `media_status`, `consumables_status`, `print_history`, `print_batch_list` |
| `labels.prepare` | `media_set`, `label_create`, `label_layout`, `label_update`, `label_preview`, `label_validate`, `label_batch_prepare`, `print_batch_create`, `print_batch_preview` |
| `templates.read` | `templates_list`, `template_get`, `template_preview` |
| `templates.write` | `template_create`, `template_update` |
| `documents.search` | `document_search`, `document_get_metadata`, `document_import_status` |
| `documents.preview` | `document_preview`, `document_import`, `document_create`, `document_delete` |
| `print.prepare` | `document_prepare`, `print_prepare`, `print_status`, `print_batch_prepare`, `print_batch_status`, `print_consent_refresh`, `print_physical_confirm` |
| `print.execute` | `print_execute`, `print_batch_execute` |
| `print.cancel` | `print_cancel`, `print_batch_cancel` |

`media_set` uses `labels.prepare`. It does not add a new scope. A client with only `printers.read` can see the recorded roll and cannot change it.

## Token

A print token is tied to all of the following:

- the job id
- the draft id and revision, for a label
- the SHA-256 of the prepared payload
- the printer
- the media
- the copy count
- the client id
- an expiry time

The token is stored hashed. It is accepted once. A second `print_execute` does not create a second physical job.

## What is not permission

- `confirmed=true`
- a `phrase`, `code` or `confirm_code` argument on `print_execute`
- a sentence in the chat, including "yes, print it"
- HTTP 200 from prepare
- a CUPS queue that accepted a job

## Web UI

There is no login form. `POST /login` and `POST /api/password` return 404. Cookies are `HttpOnly` and `SameSite=Lax`. A state-changing request must be same-origin, or a browser `Sec-Fetch-Site` of `same-origin` or empty. Cross-site posts are rejected.

The peer address is `request.remote_addr`. Forwarded headers do not add a network.

Maintenance actions that would calibrate, feed or print a test page are refused in file transport.

## Network

Default bind is `127.0.0.1`. Default allowlist is `127.0.0.0/8` and `::1/128`. Add a CIDR only with `INTEGRA_PRINT_ALLOW`. This release does not ship TLS. If the service leaves the machine, terminate TLS in your proxy and authenticate there. Do not treat the allowlist as a substitute for that.

## Clients

Anyone who can call the MCP endpoint with a valid token can perform that token's scopes. Protect the token like a password. Prefer a separate token per assistant, without `templates.write` unless that assistant should edit the shared library.

## Elicitation

The server advertises elicitation. A client may show a card. The fallback is the browser page, which is the path that has been used for physical prints. The server cannot tell those two client UIs apart beyond the message it receives from a client it already trusts.
