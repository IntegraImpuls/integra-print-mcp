# Diagnostics

- `GET /health` shows the transport and whether physical printing is enabled.
- `printer_status` is the queue view. It is not paper-out.
- `media_status` is the recorded roll. `sensor_measured` is false.
- A 403 on MCP means the peer is outside `INTEGRA_PRINT_ALLOW`, the Host header was rejected, or the bearer hash is unknown.
- A missing scope returns an error and does not write a job.
- `tsclp` logs to `TSCLP_LOG` (default `/var/log/tsclp-transfer.log`) when the backend can open that file.

The file transport is the right place to reproduce a layout bug. Do not reproduce it by printing.
