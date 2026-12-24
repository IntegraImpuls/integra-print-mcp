# Матрица совместимости

Слова статуса только VERIFIED, EXPERIMENTAL, PLANNED и UNSUPPORTED.

| Поверхность | Статус |
|---|---|
| Файловый транспорт | VERIFIED |
| MCP, 39 инструментов, версия 1.5.0 | VERIFIED |
| Фильтр `pdfguard` | VERIFIED. Тесты этого дерева закрывают известные структурные случаи, включая объект внутри объявленного потока. Это не сторонний разборщик PDF и не тест на проникновение. |
| Предпросмотр через `pdftoppm` | VERIFIED, если программа установлена |
| Linux GitHub CI | EXPERIMENTAL |
| CUPS | EXPERIMENTAL |
| USB | EXPERIMENTAL |
| Сетевые принтеры | EXPERIMENTAL |
| TSPL на физическом устройстве | EXPERIMENTAL |
| Примеры `tsc-te200` и `canon-mp495` | EXPERIMENTAL |
| Обновление с 1.3.0 без удаления таблиц | VERIFIED |
| Google Drive, ChatGPT, голос, другие облака | UNSUPPORTED |
| Адаптеры ERP и несколько площадок | PLANNED |

Универсальный сценарий клиента — это шаблон вызова, а не завершённый интеграционный тест.

Linux GitHub CI остаётся EXPERIMENTAL: workflow есть в дереве, но этот кандидат не отправлялся, и GitHub его не запускал. Шаг `pip-audit` не пропускается. На Python 3.10 он завершается ошибкой для Pillow 12.3.0. На Python 3.12, который выбирает workflow, ставится Pillow 13.0.0, и остаётся CVE-2026-137940 без опубликованного исправления.

Английская таблица: [../en/compatibility.md](../en/compatibility.md).
