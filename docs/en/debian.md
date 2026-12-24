# Debian and Ubuntu

Tested target: Debian 13, or Ubuntu 24.04 with Python 3.12.

```sh
sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip cups
sudo useradd --system --create-home --home-dir /var/lib/integra-print --shell /usr/sbin/nologin integra-print
sudo mkdir -p /opt/integra-print /etc/integra-print /var/lib/integra-print
sudo rsync -a --exclude .venv --exclude var ./ /opt/integra-print/
sudo python3 -m venv /opt/integra-print/.venv
sudo /opt/integra-print/.venv/bin/pip install -r /opt/integra-print/requirements.txt
sudo chown -R integra-print:integra-print /opt/integra-print /var/lib/integra-print /etc/integra-print
```

Install the units from `packaging/systemd/` only after `auth.json` exists. Leave `STUDIO_TRANSPORT=file` until CUPS is configured. Do not run the service as root.
