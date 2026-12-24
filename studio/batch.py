"""CSV and XLSX mapping. Values stay text so leading zeros survive."""
from __future__ import annotations

import csv
import io
from pathlib import Path

from openpyxl import Workbook, load_workbook

HEADER_MAP = {
    "название": "name", "наименование": "name", "name": "name",
    "артикул": "sku", "sku": "sku",
    "штрихкод": "barcode", "barcode": "barcode",
    "qr": "qr", "цена": "price", "price": "price",
    "количество": "copies", "qty": "copies", "экземпляры": "copies",
    "описание": "description", "производитель": "manufacturer",
    "поставщик": "supplier", "серийный": "serial_number", "серийный номер": "serial_number",
    "партия": "batch", "дата": "date", "время": "time", "вес": "weight",
    "заказ": "order_number", "компания": "company", "адрес": "description",
}


def _text_cell(value, data_type: str | None = None) -> tuple[str, str | None]:
    if value is None:
        return "", None
    if data_type == "s" or isinstance(value, str):
        return str(value), None
    if isinstance(value, float) and value.is_integer():
        return str(int(value)), "Число прочитано без ведущих нулей. Для артикула задайте в Excel текстовый формат."
    if isinstance(value, int):
        return str(value), "Число прочитано без ведущих нулей. Для артикула задайте в Excel текстовый формат."
    return str(value), None


def read_table(raw: bytes, filename: str) -> dict:
    name = filename.lower()
    warnings = []
    if name.endswith(".csv"):
        text = raw.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
    elif name.endswith(".xlsx"):
        book = load_workbook(io.BytesIO(raw), data_only=False, read_only=True)
        sheet = book.active
        rows = []
        for cells in sheet.iter_rows():
            row = []
            for cell in cells:
                value, note = _text_cell(cell.value, cell.data_type)
                if note and note not in warnings:
                    warnings.append(note)
                row.append(value)
            rows.append(row)
    else:
        raise ValueError("Нужен файл CSV или XLSX.")
    rows = [row for row in rows if any(str(cell).strip() for cell in row)]
    if not rows:
        raise ValueError("В таблице нет строк.")
    headers = [str(cell).strip() for cell in rows[0]]
    body = [[str(cell) for cell in row] for row in rows[1:]]
    suggestion = {}
    for index, header in enumerate(headers):
        key = HEADER_MAP.get(header.strip().lower())
        if key:
            suggestion[str(index)] = key
    return {"headers": headers, "rows": body, "suggestion": suggestion, "warnings": warnings}


def apply_map(table: dict, mapping: dict, copies_column: str | None = None) -> list[dict]:
    """mapping: column index string -> variable key."""
    out = []
    for row_index, row in enumerate(table["rows"], start=1):
        data = {}
        for index, key in mapping.items():
            if not key:
                continue
            position = int(index)
            data[key] = row[position] if position < len(row) else ""
        copies = 1
        if copies_column not in (None, ""):
            raw = row[int(copies_column)] if int(copies_column) < len(row) else "1"
            try:
                copies = max(1, min(50, int(str(raw).strip() or "1")))
            except ValueError:
                copies = 1
        out.append({"row": row_index, "data": data, "copies": copies})
    return out


def sequence(prefix: str, start: int, step: int, count: int) -> list[dict]:
    if count < 1 or count > 500:
        raise ValueError("Количество номеров от 1 до 500.")
    if step == 0:
        raise ValueError("Шаг не может быть нулём.")
    rows = []
    value = int(start)
    for _ in range(count):
        rows.append({"serial_number": f"{prefix}{value}"})
        value += int(step)
    return rows


def sample_table(count: int = 2) -> list[list[str]]:
    """Text rows. SKU keeps leading zeros and is not the barcode."""
    if count == 2:
        return [
            ["001234", "Кабель HDMI, 2 м", "350", "001234", "1"],
            ["001235", "Кабель HDMI, 3 м", "420", "001235", "2"],
        ]
    rows = []
    for index in range(count):
        sku = f"{index:06d}"
        barcode = "12" if index % 17 == 0 else f"460{index:08d}"
        if index % 11 == 0:
            title = "Кабель «HDMI», 3 м, экран"
        elif index % 13 == 0:
            title = "Очень длинное наименование позиции для узкой этикетки " * 3
        elif index % 19 == 0:
            title = 'Кавычка "внутри", и запятая'
        elif index % 29 == 0:
            title = "Строка\nс переносом"
        else:
            title = f"Позиция {index} кабель"
        price = "" if index % 31 == 0 else f"{(index % 40) + 0.5:.2f}".replace(".", ",")
        qty = "" if index % 23 == 0 else str((index % 6) + 1)
        rows.append([sku, title, price, barcode, qty])
    return rows


def sample_csv(rows: list[list[str]] | None = None) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Артикул", "Название", "Цена", "Штрихкод", "Количество"])
    for row in rows if rows is not None else sample_table(2):
        writer.writerow(row)
    return buffer.getvalue().encode("utf-8-sig")


def sample_xlsx(rows: list[list[str]] | None = None) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Этикетки"
    headers = ["Артикул", "Название", "Цена", "Штрихкод", "Количество"]
    sheet.append(headers)
    for row in rows if rows is not None else sample_table(2):
        sheet.append(list(row))
    for cell in sheet["A"][1:] + sheet["D"][1:]:
        cell.number_format = "@"
    raw = io.BytesIO()
    book.save(raw)
    return raw.getvalue()


def write_samples(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "etiketki-obrazec.csv").write_bytes(sample_csv())
    (dest / "etiketki-obrazec.xlsx").write_bytes(sample_xlsx())
