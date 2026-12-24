# Debian и Ubuntu

Проверенный путь: Debian 13 или Ubuntu 24.04 с Python 3.12.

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

Юниты из `packaging/systemd/` ставьте после появления `auth.json`. Оставьте `STUDIO_TRANSPORT=file`, пока CUPS не настроен. Сервис от root не запускается.
