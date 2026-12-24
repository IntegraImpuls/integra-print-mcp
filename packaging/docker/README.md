# Container

This image runs the studio in file transport as the user `integra`. It does not receive a USB device and it does not install CUPS.

The process binds `127.0.0.1` inside the container. On a Linux host, `--network host` lets you call that address. Publishing a port to other machines does not by itself widen `INTEGRA_PRINT_ALLOW`.

Physical printing stays on the host, with the systemd units, after the operator configures CUPS.

The GitHub Actions workflow builds this image and requests `/health` from inside the container network namespace.
