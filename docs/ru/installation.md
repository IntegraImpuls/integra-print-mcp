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

`--with-office` ставит LibreOffice для локального преобразования. Преобразование запускается только через `prlimit` и `unshare --user --mount --net`. Перед `soffice` скрывается фактически настроенный `STUDIO_DATA`, в том числе нестандартный путь, дерево установки, существующий `/etc/integra-print`, а также `/home` и `/root`. Не скрываются `/`, `/tmp` и каталог самой конвертации. Пути берутся из настройки службы, а не из имени документа. Если настроенный каталог скрыть нельзя или пространство имён не строится, офисный файл отклоняется и `soffice` не стартует. Отдельный системный пользователь для конвертации не добавлен: служба не может сменить uid без нового setuid-помощника. Каталог `/etc/integra-print` остаётся у root. Существующий `studio.env` получает владельца root и права 600. Скрипт не включает физическую печать.

Pillow закреплён на 13.0.0. `pip-audit` сообщает CVE-2026-137940, пока 13.1.0 нет на PyPI. Продукт не вызывает ImageMath. Проверка не отключается. Выбранное решение — дождаться выпуска. Удаление Pillow убрало бы штрихкоды, предпросмотр и импорт изображений. Неопубликованное колесо исправлением не считается.

Создайте `/etc/integra-print/auth.json` по `examples/auth.json.example` и токен скриптом `scripts/make-client.sh`. Права 600. Затем:

```sh
PRINT_MCP_HOST=127.0.0.1 PRINT_MCP_AUTH=/etc/integra-print/auth.json \
  .venv/bin/python -m integra_print_mcp
```

Адрес: `http://127.0.0.1:8092/mcp`.

Дальше: [Debian](debian.md), [сервер Linux](linux-server.md), [виртуальная машина](virtual-machine.md), [LXC](lxc.md), [CUPS](cups.md), [USB](usb.md), [сетевой принтер](network-printer.md), [термопринтер](thermal.md), [форматы](formats.md), [редактор](editor.md), [шаблоны](templates.md), [документы](documents.md), [клиенты MCP](mcp-clients.md), [авторизация](authorization.md), [удалённый доступ](remote-access.md), [резервная копия](backup.md), [восстановление](restore.md), [обновление](upgrade.md), [диагностика](diagnostics.md).
