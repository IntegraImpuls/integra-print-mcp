# Container stack

See [the Compose guide](../../docs/docker-compose.md) for the Studio and MCP stack, auth setup, persistent data, smoke check and shutdown steps.

The image uses file transport and runs as the `integra` user (UID 10001). It installs qpdf and Poppler, but not LibreOffice. Compose publishes Studio and MCP to host loopback only; neither service gets a USB device or sends physical print jobs. Office conversion stays on the native host installation.
