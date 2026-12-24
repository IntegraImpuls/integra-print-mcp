# Установка

Сначала файловый транспорт. Физическая печать — отдельный явный шаг.

```sh
git clone https://github.com/IntegraImpuls/integra-print-mcp.git
cd integra-print-mcp
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
STUDIO_TRANSPORT=file STUDIO_HOST=127.0.0.1 .venv/bin/python -m studio.web
```

`GET http://127.0.0.1:8088/health` возвращает `"physical_print": false`.

`PRINT_CONSENT_TTL_MINUTES` по умолчанию 20, допустимый диапазон 5–30. `PRINT_EXECUTE_GRACE_MINUTES` по умолчанию 10, допустимый диапазон 1–30. Кладите их в `/etc/integra-print/studio.env`, только если нужен другой срок. Неверное значение возвращается к значению по умолчанию.

[Docker Compose](../docker-compose.md) · [Debian](debian.md)

Выполните из проверенной копии на чистом Debian. Для установки без LibreOffice уберите --with-office. Обе службы используют файловый транспорт и общий каталог /var/lib/integra-print. Перенесите токен в менеджер паролей и удалите начальную копию. Повторный запуск сохраняет auth.json и токен, выставляет root:integra-print 0640. Перед обновлением сохраните данные и конфигурацию. После обновления перезапустите обе службы при пустой очереди.

Ручной запуск с доступным для чтения auth.json

```sh
PRINT_MCP_HOST=127.0.0.1 PRINT_MCP_AUTH=/etc/integra-print/auth.json \
  .venv/bin/python -m integra_print_mcp
```

Адрес: `http://127.0.0.1:8092/mcp`.

Дальше: [Debian](debian.md), [сервер Linux](linux-server.md), [виртуальная машина](virtual-machine.md), [LXC](lxc.md), [CUPS](cups.md), [USB](usb.md), [сетевой принтер](network-printer.md), [термопринтер](thermal.md), [форматы](formats.md), [редактор](editor.md), [шаблоны](templates.md), [документы](documents.md), [клиенты MCP](mcp-clients.md), [авторизация](authorization.md), [удалённый доступ](remote-access.md), [резервная копия](backup.md), [восстановление](restore.md), [обновление](upgrade.md), [диагностика](diagnostics.md).
