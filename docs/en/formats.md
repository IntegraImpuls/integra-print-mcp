# Label formats

| Id | Size | Dots | Example profile |
|---|---|---|---|
| `THERMO-ECO-100x50` | 100×50 mm | 800×400 | SPEED 4, DENSITY 8, SHIFT −9,17 |
| `THERMO-ECO-75x120` | 75×120 mm | 600×960 | SPEED 4, DENSITY 8, SHIFT 0,0 |

Factory comparison, not the example profile: SPEED 5, DENSITY 8, SHIFT 0,0, GAP assumed 3 mm.

`media_set` records which roll the operator installed. It does not read the gap sensor. A new label's size does not change the record. A mismatch blocks `print_prepare` with `print_block=roll`.

## Documents the client already holds

`document_import` accepts PDF, text, Markdown, HTML, PNG, JPEG, TIFF, DOCX, XLSX, PPTX, ODT and ODS as bytes in the tool call. A file larger than one argument can arrive in at most eight chunks. The server does not fetch a URL and does not sign in to a cloud drive. Office bytes are converted by local LibreOffice with macros disabled, then the PDF check runs. Text can be several A4 pages, with headings, paragraphs, a simple table and page numbers, up to 20 pages.

An operator printer in `printers.json` is listed and can be previewed. Its profile does not receive the sample printer's speed, density or shift. A job for it is not sent to a queue.
