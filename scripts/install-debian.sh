#!/bin/sh
# Install Integra Print MCP on Debian or Ubuntu.
# File transport is the default. This script does not enable a physical printer
# and does not open the service beyond loopback.
set -eu
if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root." >&2
  exit 1
fi
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
OFFICE=0
if [ "${1:-}" = "--with-office" ]; then
  OFFICE=1
fi
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y python3 python3-venv python3-pip qpdf poppler-utils ca-certificates
if [ "$OFFICE" -eq 1 ]; then
  apt-get install -y libreoffice-writer-nogui libreoffice-calc-nogui libreoffice-impress-nogui
fi
if ! id integra-print >/dev/null 2>&1; then
  useradd --system --create-home --home-dir /var/lib/integra-print --shell /usr/sbin/nologin integra-print
fi
install -d -o integra-print -g integra-print -m 0750 /var/lib/integra-print
install -d -o root -g integra-print -m 0750 /etc/integra-print
if [ -e /etc/integra-print/studio.env ]; then
  chown root:root /etc/integra-print/studio.env
  chmod 0600 /etc/integra-print/studio.env
fi
if [ "$ROOT" != "/opt/integra-print" ]; then
  mkdir -p /opt/integra-print
  cp -a "$ROOT"/. /opt/integra-print/
fi
chown -R integra-print:integra-print /opt/integra-print
if [ ! -x /opt/integra-print/.venv/bin/python ]; then
  # A minimal container has no sudo. The service user still owns the virtualenv.
  su -s /bin/sh integra-print -c 'python3 -m venv /opt/integra-print/.venv && /opt/integra-print/.venv/bin/pip install --no-cache-dir -r /opt/integra-print/requirements.txt'
fi
install -m 0644 "$ROOT/packaging/systemd/integra-print-studio.service" /etc/systemd/system/integra-print-studio.service
install -m 0644 "$ROOT/packaging/systemd/integra-print-mcp.service" /etc/systemd/system/integra-print-mcp.service
systemctl daemon-reload
systemctl enable --now integra-print-studio.service
echo "Studio listens on 127.0.0.1:8088 with file transport. Physical printing stays off."
echo "Before enabling integra-print-mcp.service, make auth.json readable by user integra-print: root:integra-print mode 640, or owner integra-print mode 600. A root-owned mode 600 file is refused."
