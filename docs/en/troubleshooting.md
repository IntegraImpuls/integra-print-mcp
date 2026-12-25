# Troubleshooting

Also see [diagnostics.md](diagnostics.md).

| What you see | What it means |
|---|---|
| `PDF_ACTIVE_CONTENT` | The PDF named JavaScript, a launch action, or an embedded file. |
| `PDF_SIZE_LIMIT` | The PDF is over 8 MiB. Raising the MCP body limit does not allow a larger PDF. |
| `PDF_RENDER_TIMEOUT` | `pdftoppm` exceeded its time. The import was not kept. |
| Preview tool missing | Install Poppler and put `pdftoppm` on `PATH`. The render-timeout test is the only test that skips when it is missing. |
| Expired token | Call `print_consent_refresh`. The old token stays dead. |
| Same idempotency key, different payload | Conflict. Use a new key. |
| `AWAITING_CONFIRMATION` on a repeat | That status is not cached. Prepare again only if you intend a new permission. |
| `paper_out_confirmed` is false after execute | Expected. Execute is handoff. Acceptance is the page. |

File backend checks: `STUDIO_TRANSPORT=file` and `STUDIO_LP` unset, then `python scripts/smoke_file_backend.py`.
