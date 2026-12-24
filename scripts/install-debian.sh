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
apt-get install -y python3 python3-venv python3-pip qpdf poppler-utils ca-certificates rsync util-linux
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
  install -d -o root -g root -m 0755 /opt/integra-print
  rsync -a --chown=root:root --exclude=.git --exclude=.venv --exclude=var \
    --exclude=__pycache__ --exclude='.env*' --exclude='*.db*' --exclude='._*' \
    --exclude=.DS_Store "$ROOT/" /opt/integra-print/
fi
cd /opt/integra-print
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
# Older installations have a service-owned venv. Never execute it as root.
if [ "$(stat -c %u .venv)" = 0 ]; then
  .venv/bin/python -m pip install -r requirements.txt
else
  runuser -u integra-print -- .venv/bin/python -m pip install -r requirements.txt
fi
if [ ! -e /etc/integra-print/auth.json ]; then
  python3 - <<'AUTH'
import hashlib, json, os, secrets
from pathlib import Path
os.umask(0o077)
config = Path("/etc/integra-print")
token = secrets.token_urlsafe(32)
auth = json.loads(Path("examples/auth.json.example").read_text())
auth["clients"][0]["sha256"] = hashlib.sha256(token.encode()).hexdigest()
with (config / "initial-token").open("x") as f:
    print(token, file=f)
with (config / "auth.json").open("x") as f:
    json.dump(auth, f)
AUTH
  echo "Read /etc/integra-print/initial-token as root, move it to your password manager and remove the bootstrap copy."
fi
chown root:integra-print /etc/integra-print/auth.json
chmod 0640 /etc/integra-print/auth.json
runuser -u integra-print -- test -r /etc/integra-print/auth.json
install -m 0644 "$ROOT/packaging/systemd/integra-print-studio.service" /etc/systemd/system/integra-print-studio.service
install -m 0644 "$ROOT/packaging/systemd/integra-print-mcp.service" /etc/systemd/system/integra-print-mcp.service
systemctl daemon-reload
systemctl enable --now integra-print-studio.service integra-print-mcp.service
echo "Check systemctl status integra-print-{studio,mcp}. Fresh installs use loopback and file transport."
