# Container

This image runs the studio in file transport as the user `integra`. It does not receive a USB device and it does not install CUPS.

`docker compose` in this directory sets `STUDIO_HOST=0.0.0.0` inside the container and publishes `127.0.0.1:8088` on the host. The process then sees Docker's userland proxy, not the host loopback, so the compose file sets `INTEGRA_PRINT_ALLOW=172.16.0.0/12`. That entry is the bridge. It does not publish the port on the LAN, and `X-Forwarded-For` is still ignored. A bare `docker run` keeps the image default `STUDIO_HOST=127.0.0.1`. On a Linux host, `--network host` lets you call that address. Publishing a port to other machines does not by itself widen `INTEGRA_PRINT_ALLOW`.

Physical printing stays on the host, with the systemd units, after the operator configures CUPS.

The GitHub Actions workflow builds this image and requests `/health` from inside the container network namespace.
