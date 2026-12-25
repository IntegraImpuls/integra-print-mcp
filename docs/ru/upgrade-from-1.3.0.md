# Обновление с 1.3.0

Обновитесь до версии 1.5.0, используя актуальный код со [страницы выпусков](https://github.com/IntegraImpuls/integra-print-mcp/releases/latest). См. [примечания к выпуску](release-notes.md), [руководство по установке](installation.md) и [правила безопасности](../../SECURITY.md).

Сохраните `STUDIO_DATA`. Открыватель базы добавляет `print_batches`, `imported_docs` и `physical_accepts` и не удаляет старые таблицы. Зависимости те же. Версия сервера — `1.5.0`, инструментов — 39.

Тело MCP — 12000000 байт. PDF — не больше 8 МиБ.

Файловый транспорт: VERIFIED тестами этого дерева. CUPS, USB, сетевые принтеры и TSPL: EXPERIMENTAL. Linux GitHub CI: EXPERIMENTAL.

Английская версия: [../en/upgrade-from-1.3.0.md](../en/upgrade-from-1.3.0.md).
