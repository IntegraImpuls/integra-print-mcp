# Architecture

Integra Print MCP is one repository and two processes. They import the same Python library.

```mermaid
flowchart TD
  assistant[AI assistant]
  client[MCP client]
  mcp[integra_print_mcp]
  auth[Bearer SHA-256 and scope]
  api[studio.mcpapi]
  human[Browser page or MCP elicitation]
  render[studio.render and engine.tspl]
  gate[studio.printflow token]
  file[File spool]
  cups[CUPS lp]
  tsclp[backends/cups/tsclp]
  usb[usblp character device]
  net[Network CUPS printer]
  assistant --> client --> mcp --> auth --> api
  api --> human
  human --> gate
  api --> render --> gate
  gate --> file
  gate --> cups
  cups --> tsclp --> usb
  cups --> net
```

## Label

1. `label_create` stores a draft. The requested size does not change the recorded roll.
2. `label_layout` and `label_update` edit that draft. The server places objects. Coordinates from the client are not required.
3. `label_preview` returns the server PNG.
4. `label_validate` compares the draft with the recorded roll.
5. `print_prepare` renders again, hashes the payload and issues a token if the roll matches.

## Document

1. `document_search` reads `PRINT_MCP_CATALOG`. Entries need `"synthetic": true` unless the operator sets `PRINT_MCP_ALLOW_REAL=1`. Caller imports use the same flag and `source=client_bytes`.
2. `document_import` accepts PDF bytes from the client. `pdfguard` rejects active content and files over 8 MiB. The MCP body limit is 12000000 bytes.
3. `document_prepare` builds a job for the selected pages. File transport does not call a printer.
4. The same token rules apply. An A4 job does not use the thermal roll record.

## Confirmation

```mermaid
sequenceDiagram
  participant C as Client
  participant M as MCP
  participant H as Person
  participant P as Printer
  C->>M: print_prepare
  M-->>C: token and page URL
  H->>M: open the page and confirm that revision
  C->>M: print_execute token
  M->>P: one submit
  M-->>C: SENT_TO_PRINTER
  Note over M,P: Queue acceptance is not paper-out
```

## Recorded roll

`media_status` reads the recorded id. `media_set` writes it after the operator says the roll was changed. The tool checks the format, refuses an unknown size, refuses the change while a TE200 queue is busy, voids unused tokens for the other size, and writes an audit row. It does not calibrate, feed or print.

## Job life

`AWAITING_CONFIRMATION` → `SENT_TO_PRINTER` or `CANCELLED`. A job already sent is not silently cancelled and is not printed again by a repeated `print_execute`. A later operator acceptance can be stored as `owner_verified`. That status is not a queue status.

## Trust

The MCP process and the studio are the same operator's software. A client that holds `print.execute` can submit a token the server already issued. The server does not see the pixels of a chat button. Keep the listener on a network you trust.

## Errors

- Unknown tool or missing scope: the call is refused, no job is written.
- Same idempotency key and same request: the stored result is returned.
- Same key and a different request: the call is refused.
- Roll mismatch: `print_block` is `roll`. The draft is kept.
- Busy queue: the recorded roll stays as it was.
- `lp` failure: the job is `FAILED`. There is no automatic retry.

## Repeat protection

Idempotency keys are stored with the request hash. Print tokens are single use. A changed revision invalidates the previous token.
