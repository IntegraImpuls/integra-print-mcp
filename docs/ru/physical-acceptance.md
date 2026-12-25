# Физическая приёмка

`print_physical_confirm` возвращает только адрес страницы и не ставит `owner_verified`. Фразу, число и `confirmed` аргументом инструмент не принимает.

Человек открывает `/print/accept/<token>` и сам вводит фразу приёмки. Cookie `vps_accept` — HMAC от `accept:` и токена, HttpOnly, SameSite Strict, путь только этого токена. Заголовок `X-Studio-Mcp` отклоняется. Страница не отправляет задание на принтер.

Неполное число — частичная приёмка, без `paper_out_confirmed`. Полное число записывает `owner_verified` и повторно не печатает.

Файловый транспорт: VERIFIED.

Английская версия: [../en/physical-acceptance.md](../en/physical-acceptance.md).
