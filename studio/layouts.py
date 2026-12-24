"""Fifteen compositions per roll. Coordinates are placed for that roll, not scaled from the other."""
from __future__ import annotations

from studio.model import blank_document


def _var(key, title, kind="text", required=False, default=""):
    return {
        "key": key, "title": title, "type": kind, "required": required,
        "default": default, "format": "", "max_length": 160, "wrap": True, "autofit": True,
    }


def _text(oid, x, y, w, h, text, size=12, bold=False, align="left", **extra):
    obj = {
        "id": oid, "type": "text", "name": oid, "x_mm": x, "y_mm": y, "w_mm": w, "h_mm": h, "z": 3,
        "text": text, "font": "PT Sans", "size_pt": size, "bold": bold, "align": align,
        "valign": "middle", "wrap": True, "color": "black", "fill": "transparent", "autofit": True, "min_pt": 7,
    }
    obj.update(extra)
    return obj


def _bar(oid, x, y, w, h, value="{{barcode}}"):
    return {
        "id": oid, "type": "barcode", "name": "Штрихкод", "x_mm": x, "y_mm": y, "w_mm": w, "h_mm": h, "z": 4,
        "symbology": "code128", "value": value, "module_dots": 2, "human": True, "human_pos": "bottom", "human_pt": 7,
    }


def _qr(oid, x, y, size, value="{{qr}}"):
    return {
        "id": oid, "type": "qr", "name": "QR", "x_mm": x, "y_mm": y, "w_mm": size, "h_mm": size, "z": 4,
        "symbology": "qr", "value": value, "ecc": "M", "module_dots": 2, "human": False,
    }


def _dm(oid, x, y, size):
    return {
        "id": oid, "type": "datamatrix", "name": "Data Matrix", "x_mm": x, "y_mm": y, "w_mm": size, "h_mm": size, "z": 4,
        "symbology": "datamatrix", "value": "{{sku}}", "module_dots": 2, "human": False,
    }


def _shape(oid, shape, x, y, w, h, **extra):
    obj = {
        "id": oid, "type": "shape", "name": shape, "shape": shape, "x_mm": x, "y_mm": y, "w_mm": w, "h_mm": h,
        "z": 1, "stroke_mm": 0.3, "color": "black", "fill": "transparent", "radius_mm": 0,
    }
    obj.update(extra)
    return obj


def _doc(media, name, category, variables, objects):
    doc = blank_document(media, name)
    doc["category"] = category
    doc["variables"] = variables
    doc["objects"] = objects
    return doc


def _wide():
    media = "THERMO-ECO-100x50"
    name = _var("name", "Название", required=True, default="Кабель HDMI")
    sku = _var("sku", "Артикул", default="HDMI-3M")
    barcode = _var("barcode", "Штрихкод", "barcode", True, default="460000000001")
    price = _var("price", "Цена", "number", default="490")
    qr = _var("qr", "Ссылка", "qr", default="https://example.com/hdmi")
    common = [name, sku, barcode]
    return [
        _doc(media, "Полка: цена справа", "товар", [name, price, sku], [
            _text("n", 3, 4, 58, 16, "{{name}}", 16, True),
            _text("s", 3, 24, 58, 8, "{{sku}}", 11),
            _shape("rule", "vline", 64, 4, 1, 42),
            _text("p", 68, 10, 28, 22, "{{price}}", 26, True, "right"),
        ]),
        _doc(media, "Лента: код снизу", "товар", common, [
            _text("n", 3, 3, 94, 12, "{{name}}", 16, True),
            _text("s", 3, 16, 40, 8, "{{sku}}", 11),
            _bar("b", 6, 26, 88, 20),
        ]),
        _doc(media, "Карточка с QR справа", "товар", [name, sku, qr], [
            _text("n", 3, 6, 60, 18, "{{name}}", 16, True),
            _text("s", 3, 28, 60, 10, "{{sku}}", 12),
            _qr("q", 70, 8, 24),
        ]),
        _doc(media, "Крупный артикул", "учёт", [sku, name], [
            _text("k", 3, 3, 94, 7, "АРТИКУЛ", 9, align="center"),
            _text("s", 3, 12, 94, 22, "{{sku}}", 28, True, "center"),
            _text("n", 3, 36, 94, 10, "{{name}}", 11, align="center"),
        ]),
        _doc(media, "Рамка склада", "склад", [name, sku], [
            _shape("frame", "rect", 2, 2, 96, 46, stroke_mm=0.5),
            _text("n", 6, 6, 88, 14, "{{name}}", 16, True),
            _text("s", 6, 26, 88, 14, "{{sku}}", 18, True),
        ]),
        _doc(media, "Таблица характеристик", "товар", [name, sku, price], [
            _shape("table", "table", 3, 16, 94, 30, rows=3, cols=2),
            _text("n", 3, 3, 94, 10, "{{name}}", 14, True),
            _text("a", 5, 18, 40, 8, "Артикул", 9),
            _text("b", 50, 18, 44, 8, "{{sku}}", 11, True),
            _text("c", 5, 28, 40, 8, "Цена", 9),
            _text("d", 50, 28, 44, 8, "{{price}}", 12, True),
        ]),
        _doc(media, "Чёрная шапка", "товар", [name, sku], [
            _shape("band", "rect", 0, 0, 100, 14, fill="black", color="black"),
            _text("n", 3, 1, 94, 12, "{{name}}", 14, True, color="white"),
            _text("s", 3, 20, 94, 18, "{{sku}}", 20, True),
        ]),
        _doc(media, "Количество в круге", "склад", [name, _var("quantity", "Количество", "number", default="12"), barcode], [
            _shape("badge", "circle", 3, 3, 22, 22),
            _text("q", 3, 6, 22, 16, "{{quantity}}", 14, True, "center"),
            _text("n", 30, 4, 66, 16, "{{name}}", 14, True),
            _bar("b", 6, 28, 88, 18),
        ]),
        _doc(media, "Код слева, текст справа", "товар", common, [
            _bar("b", 3, 8, 48, 34),
            _text("n", 54, 8, 42, 16, "{{name}}", 13, True),
            _text("s", 54, 28, 42, 12, "{{sku}}", 12),
        ]),
        _doc(media, "Отправитель и получатель", "адрес", [
            _var("company", "Отправитель", default="Склад"),
            _var("description", "Получатель", default="Мастерская"),
        ], [
            _text("a", 3, 2, 44, 6, "ОТКУДА", 8),
            _text("b", 3, 8, 44, 14, "{{company}}", 12, True),
            _shape("split", "vline", 50, 3, 1, 44),
            _text("c", 54, 2, 42, 6, "КУДА", 8),
            _text("d", 54, 8, 42, 32, "{{description}}", 13, True),
        ]),
        _doc(media, "Место под логотип", "товар", [name, _var("company", "Компания", default="Мастерская")], [
            _shape("logo", "roundrect", 3, 6, 30, 24, radius_mm=2),
            _text("h", 6, 14, 24, 8, "ЛОГО", 9, align="center"),
            _text("c", 38, 8, 58, 10, "{{company}}", 12),
            _text("n", 38, 20, 58, 16, "{{name}}", 16, True),
        ]),
        _doc(media, "Data Matrix и артикул", "учёт", [name, sku], [
            _dm("d", 4, 8, 28),
            _text("n", 38, 8, 58, 14, "{{name}}", 14, True),
            _text("s", 38, 26, 58, 12, "{{sku}}", 16, True),
        ]),
        _doc(media, "Только цена", "товар", [name, price], [
            _text("n", 3, 4, 94, 10, "{{name}}", 12, align="center"),
            _text("p", 3, 16, 94, 26, "{{price}} ₽", 32, True, "center"),
        ]),
        _doc(media, "Серия и дата", "учёт", [
            name,
            _var("serial_number", "Серия", default="SN-1001"),
            _var("date", "Дата", "date", default="2026-03-15"),
        ], [
            _text("n", 3, 3, 94, 10, "{{name}}", 13, True),
            _shape("rule", "hline", 3, 16, 94, 1),
            _text("s", 3, 20, 58, 18, "{{serial_number}}", 16, True),
            _text("dt", 64, 24, 32, 12, "{{date}}", 11, align="right"),
        ]),
        _doc(media, "Стрелка направления", "склад", [name, sku], [
            _shape("arrow", "arrow", 3, 18, 28, 12),
            _text("n", 36, 6, 60, 16, "{{name}}", 15, True),
            _text("s", 36, 26, 60, 12, "{{sku}}", 13),
        ]),
    ]


def _tall():
    media = "THERMO-ECO-75x120"
    name = _var("name", "Название", required=True, default="Кабель HDMI 3 м")
    sku = _var("sku", "Артикул", default="HDMI-3M")
    barcode = _var("barcode", "Штрихкод", "barcode", True, default="460000000001")
    price = _var("price", "Цена", "number", default="490")
    qr = _var("qr", "Ссылка", "qr", default="https://example.com/hdmi")
    return [
        _doc(media, "Вертикальная карточка", "товар", [name, sku, qr, barcode], [
            _text("n", 4, 4, 67, 16, "{{name}}", 16, True, "center"),
            _text("s", 4, 22, 67, 10, "{{sku}}", 12, align="center"),
            _qr("q", 22, 36, 30),
            _bar("b", 4, 74, 67, 36),
        ]),
        _doc(media, "Боковая полоса", "склад", [name, sku, barcode], [
            _shape("band", "rect", 0, 0, 8, 120, fill="black", color="black"),
            _text("n", 12, 6, 58, 22, "{{name}}", 16, True),
            _text("s", 12, 32, 58, 14, "{{sku}}", 14, True),
            _bar("b", 12, 70, 56, 36),
        ]),
        _doc(media, "Ценник на высоту", "товар", [name, price, sku], [
            _text("k", 4, 8, 67, 8, "ЦЕНА", 10, align="center"),
            _text("p", 4, 20, 67, 28, "{{price}}", 36, True, "center"),
            _shape("rule", "hline", 10, 54, 55, 1),
            _text("n", 4, 60, 67, 20, "{{name}}", 14, align="center"),
            _text("s", 4, 86, 67, 12, "{{sku}}", 12, align="center"),
        ]),
        _doc(media, "Две адресные рамки", "адрес", [
            _var("company", "Отправитель", default="Склад"),
            _var("description", "Получатель", default="Мастерская"),
        ], [
            _shape("a", "rect", 4, 4, 67, 48),
            _text("al", 8, 8, 59, 8, "ОТКУДА", 9),
            _text("av", 8, 18, 59, 26, "{{company}}", 14, True),
            _shape("b", "rect", 4, 58, 67, 56),
            _text("bl", 8, 62, 59, 8, "КУДА", 9),
            _text("bv", 8, 74, 59, 32, "{{description}}", 14, True),
        ]),
        _doc(media, "Код посередине", "товар", [name, sku, barcode, qr], [
            _text("n", 4, 4, 67, 14, "{{name}}", 15, True),
            _text("s", 4, 20, 67, 10, "{{sku}}", 12),
            _bar("b", 4, 36, 67, 32),
            _qr("q", 24, 78, 26),
        ]),
        _doc(media, "Спецификация в четыре строки", "товар", [name, sku, price, _var("weight", "Вес", default="0,2 кг")], [
            _text("n", 4, 4, 67, 14, "{{name}}", 15, True),
            _shape("t", "table", 4, 24, 67, 80, rows=4, cols=2),
            _text("a", 6, 28, 28, 14, "Артикул", 10),
            _text("b", 36, 28, 32, 14, "{{sku}}", 11, True),
            _text("c", 6, 48, 28, 14, "Цена", 10),
            _text("d", 36, 48, 32, 14, "{{price}}", 12, True),
            _text("e", 6, 68, 28, 14, "Вес", 10),
            _text("f", 36, 68, 32, 14, "{{weight}}", 11),
        ]),
        _doc(media, "Кабель: длина отдельно", "товар", [name, sku, barcode, _var("description", "Длина", default="3 метра")], [
            _text("k", 4, 6, 67, 8, "КАБЕЛЬ", 10, align="center"),
            _text("n", 4, 16, 67, 18, "{{name}}", 14, True, "center"),
            _text("len", 4, 38, 67, 16, "{{description}}", 18, True, "center"),
            _text("s", 4, 58, 67, 10, "{{sku}}", 12, align="center"),
            _bar("b", 4, 74, 67, 36),
        ]),
        _doc(media, "Стрелка вниз", "склад", [name, sku], [
            _text("n", 4, 6, 67, 16, "{{name}}", 15, True, "center"),
            _text("s", 4, 24, 67, 12, "{{sku}}", 13, align="center"),
            _shape("arrow", "arrow", 28, 48, 18, 40),
        ]),
        _doc(media, "Инвентарный номер", "учёт", [name, _var("serial_number", "Инв. номер", required=True, default="INV-2041")], [
            _text("k", 4, 10, 67, 8, "ИНВЕНТАРЬ", 10, align="center"),
            _text("s", 4, 28, 67, 28, "{{serial_number}}", 22, True, "center"),
            _shape("rule", "hline", 12, 64, 51, 1),
            _text("n", 4, 72, 67, 28, "{{name}}", 14, align="center"),
        ]),
        _doc(media, "Двойная рамка", "товар", [name, sku, price], [
            _shape("outer", "rect", 3, 3, 69, 114, stroke_mm=0.6),
            _shape("inner", "rect", 7, 7, 61, 106, stroke_mm=0.25),
            _text("n", 12, 16, 51, 24, "{{name}}", 16, True, "center"),
            _text("p", 12, 48, 51, 20, "{{price}}", 22, True, "center"),
            _text("s", 12, 80, 51, 16, "{{sku}}", 12, align="center"),
        ]),
        _doc(media, "Круглый значок сверху", "товар", [name, sku, qr], [
            _shape("badge", "circle", 20, 6, 34, 34),
            _text("mark", 20, 16, 34, 14, "VM", 16, True, "center"),
            _text("n", 4, 46, 67, 18, "{{name}}", 15, True, "center"),
            _text("s", 4, 66, 67, 10, "{{sku}}", 12, align="center"),
            _qr("q", 22, 82, 30),
        ]),
        _doc(media, "Узкие колонки", "склад", [name, sku, _var("batch", "Партия", default="B-12")], [
            _text("n", 4, 4, 67, 16, "{{name}}", 14, True),
            _shape("split", "vline", 37, 28, 1, 80),
            _text("a", 4, 32, 30, 20, "Артикул\n{{sku}}", 11),
            _text("b", 42, 32, 28, 20, "Партия\n{{batch}}", 11),
            _shape("box", "rect", 4, 70, 67, 40),
        ]),
        _doc(media, "Предупреждение снизу", "товар", [name, sku], [
            _text("n", 4, 8, 67, 24, "{{name}}", 16, True),
            _text("s", 4, 36, 67, 16, "{{sku}}", 14),
            _shape("band", "rect", 0, 96, 75, 24, fill="black", color="black"),
            _text("w", 4, 98, 67, 18, "ХРУПКОЕ", 16, True, "center", color="white"),
        ]),
        _doc(media, "Матрица по центру", "учёт", [name, sku], [
            _text("n", 4, 6, 67, 16, "{{name}}", 14, True, "center"),
            _dm("d", 18, 32, 38),
            _text("s", 4, 78, 67, 16, "{{sku}}", 14, True, "center"),
        ]),
        _doc(media, "Партия, дата, вес", "учёт", [
            name,
            _var("batch", "Партия", default="B-12"),
            _var("date", "Дата", "date", default="2026-03-15"),
            _var("weight", "Вес", default="0,2 кг"),
        ], [
            _text("n", 4, 4, 67, 16, "{{name}}", 15, True),
            _text("a", 4, 28, 67, 16, "{{batch}}", 18, True),
            _text("b", 4, 50, 67, 16, "{{date}}", 16),
            _text("c", 4, 74, 67, 20, "{{weight}}", 20, True),
            _shape("rule", "hline", 4, 24, 67, 1),
        ]),
    ]


def catalog_layouts() -> list[dict]:
    return _wide() + _tall()
