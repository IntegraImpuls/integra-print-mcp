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

В [CI](https://github.com/IntegraImpuls/integra-print-mcp/actions/workflows/ci.yml) проверяются установка, Compose и целостность. [Открытое замечание аудита](../../SECURITY.md) учитывается отдельно.

Английская таблица: [../en/compatibility.md](../en/compatibility.md).

Debian 13 amd64, файловый транспорт. Базовый клиент видит 37 инструментов. Право templates.write для доверенного редактора добавляет template_create и template_update (итого 39). ARM64 и Raspberry Pi не испытывались.
