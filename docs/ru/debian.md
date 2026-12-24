# Debian

Выполните из проверенной копии на чистом Debian. Для установки без LibreOffice уберите --with-office. Обе службы используют файловый транспорт и общий каталог /var/lib/integra-print. Перенесите токен в менеджер паролей и удалите начальную копию. Повторный запуск сохраняет auth.json и токен, выставляет root:integra-print 0640. Перед обновлением сохраните данные и конфигурацию. После обновления перезапустите обе службы при пустой очереди.

```sh
sudo sh scripts/install-debian.sh --with-office
sudo cat /etc/integra-print/initial-token
systemctl status integra-print-studio integra-print-mcp
curl -fsS http://127.0.0.1:8088/health
```
