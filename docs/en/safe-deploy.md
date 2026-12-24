# Safe deploy

Status: publishing this service on the open internet is UNSUPPORTED.

- Bind to loopback. Add a CIDR only with `INTEGRA_PRINT_ALLOW` for a hop you administer.
- Ignore `X-Forwarded-For`. The peer address is the TCP peer.
- Keep bearer tokens out of git. The server stores SHA-256 only.
- Keep `STUDIO_TRANSPORT=file` until a person has reviewed a real queue. Do not set `STUDIO_LP` for tests.
- The studio has no password in this release. The trust boundary is the network.
- Terminate TLS in your own proxy if the service leaves the machine. This tree does not ship TLS.
- An MCP body may be 12000000 bytes. That does not raise the 8 MiB PDF cap.

File-backend tests are VERIFIED. A production CUPS deploy is EXPERIMENTAL.
