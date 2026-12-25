# Debian

Run from a trusted checkout on a fresh Debian host. Omit --with-office for a smaller installation. Both services use file transport and share /var/lib/integra-print. Move the initial token to your password manager and remove the bootstrap copy. A repeat install preserves auth.json, fixes its mode to root:integra-print 0640 and does not rotate the token. Back up data and configuration before upgrades. Restart both units after updating idle services.

```sh
sudo sh scripts/install-debian.sh --with-office
sudo cat /etc/integra-print/initial-token
systemctl status integra-print-studio integra-print-mcp
curl -fsS http://127.0.0.1:8088/health
```
