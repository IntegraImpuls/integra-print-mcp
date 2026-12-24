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

Linux GitHub CI остаётся EXPERIMENTAL. Прогон [51670230007](https://github.com/IntegraImpuls/integra-print-mcp/actions/runs/51670230007) на коммите `707678d`: тесты, проверка секретов и здоровье образа прошли. Задание тестов остановилось на `pip-audit` из-за pillow 13.0.0 и CVE-2026-137940. Проверка ссылок в документации после этого шага не запускалась и локально прошла. Проверка не отключается. Pillow 13.1.0 на PyPI нет.

Английская таблица: [../en/compatibility.md](../en/compatibility.md).
