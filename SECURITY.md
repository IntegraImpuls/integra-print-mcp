# Security policy

Integra Print MCP 1.5.0 is a trusted-network service. It is not safe to publish on the open internet as shipped. 1.4.1 was not published.

## Report

Use a private GitHub security advisory on this repository. Do not open a public issue for an unfixed vulnerability. Do not include a live token, a database, or a customer document.

## What the server does

- Stores bearer tokens as SHA-256 only.
- Ignores `X-Forwarded-For`.
- Allows loopback until `INTEGRA_PRINT_ALLOW` lists extra CIDRs.
- Rejects `confirmed=true` and a confirmation phrase passed as a tool argument.
- Limits an MCP HTTP body to 12000000 bytes. `pdfguard` still rejects PDF bytes above 8 MiB.
- `print_physical_confirm` only returns a page URL. It does not set `owner_verified`. The human types the acceptance phrase on that page.
- Binds a print token to the payload hash, revision, printer, media, copies and client.
- Expires the token and refuses a second use.
- Voids unused tokens when the layout changes or the recorded roll no longer matches.
- Refuses a roll change while a TE200 queue has a job. It does not cancel that job.

## What the server does not do

- It does not prove, cryptographically, that a human pressed a button inside an MCP client. Elicitation is a client dialog. A trusted client can still send the acceptance the server expects.
- It does not authenticate the web UI with a password in this release.
- It does not measure the label gap. `media_set` records what the operator said.
- Pillow 13.0.0 is affected by CVE-2026-137940; the [upstream advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) currently lists no patched release. The advisory affects `ImageMath` integer division and modulo when an untrusted mode-`I` image pixel is `INT32_MIN` and the other operand is `-1`. Public application code decodes images, including TIFF input, but has no `ImageMath` import or call, so the vulnerable operation is not currently reachable through the reviewed public code paths. The current CI exception is limited to this finding and expires 2027-02-01; any new or different advisory and an upstream fix must fail CI and trigger reassessment. This is a conditional risk acceptance, not a clean dependency result.

## Supported use

Run the services on localhost or on a network you trust. Terminate TLS and authentication in your own proxy if people connect from outside that network. Do not put production tokens in GitHub Actions.

## Release decision and review

The documented impact is a process crash. Document import limits input to 8 MiB and images to 8,000 pixels per edge and 24 megapixels. These checks reduce resource pressure. They do not fix the upstream arithmetic bug. Image decoding runs in the service process and does not inherit the Office sandbox. Keep untrusted networks away from Studio. No test can guarantee the safety of every input.

The unfiltered pip-audit JSON is uploaded by CI. Review the exception whenever image arithmetic or dependencies change. Dependabot checks weekly. On a stable fix, update both dependency declarations, regenerate the SPDX inventory, run the full file-only regression suite and audit, and remove the exception before publishing a patch.

## Ограничение Pillow 13.0.0

[CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) может привести к аварийному завершению процесса при определённых операциях целочисленного деления или вычисления остатка в ImageMath. Импорт принимает изображения, в том числе TIFF. В проверенных путях приложения вызовов этих операций не найдено. Лимиты импорта документов составляют 8 МиБ, 8 000 пикселей по стороне и 24 мегапикселя. Декодирование идёт внутри службы. Изоляция Office на него не распространяется.

Замечание остаётся открытым. До 1 февраля 2027 года допускается только это конкретное замечание для Pillow 13.0.0 при отсутствии исправления. При изменении обработки изображений оценку нужно повторить. После выхода исправления предусмотрены обновление зависимостей и SBOM, повторный аудит и регрессия. Используйте доверенную сеть и ограничьте доступ к студии.

## Native PDF utilities

Install distribution security updates for qpdf, Poppler and LibreOffice. The Python audit does not cover them. The file transport still processes documents, so use trusted inputs. On Linux, PDF preview requires prlimit and limits each Poppler renderer to 800 MiB of address space, 25 CPU seconds and 80 MiB per output file, with a separate wall timeout. Resource limits do not fix library bugs or guarantee isolation. Review [Debian Poppler notices](https://security-tracker.debian.org/tracker/source-package/poppler) and [Debian qpdf notices](https://security-tracker.debian.org/tracker/source-package/qpdf) for your package versions.

Обновляйте qpdf, Poppler и LibreOffice средствами ОС. Проверка Python их не охватывает. В Linux каждый процесс отрисовки PDF ограничен 800 МиБ адресного пространства, 25 секундами CPU и 80 МиБ на файл. Действует отдельный таймаут. Это ограничивает расход ресурсов, но не исправляет ошибки библиотек. Обрабатывайте документы из доверенных источников.
