"""Starter library. Placeholder words only, no real counterparties."""
from __future__ import annotations

from studio.model import blank_document


def _var(key, title, kind="text", required=False, default=""):
    return {
        "key": key, "title": title, "type": kind, "required": required,
        "default": default, "format": "", "max_length": 120, "wrap": True, "autofit": False,
    }


def _text(oid, x, y, w, h, text, size=12, bold=False, align="left"):
    return {
        "id": oid, "type": "text", "x_mm": x, "y_mm": y, "w_mm": w, "h_mm": h, "z": 1,
        "rotation": 0, "text": text, "font": "PT Sans", "size_pt": size, "bold": bold,
        "align": align, "valign": "middle", "color": "black", "fill": "transparent",
        "wrap": True, "line_height": 1.1, "padding_mm": 0.4,
    }


def _bar(oid, x, y, w, h, value):
    return {
        "id": oid, "type": "barcode", "x_mm": x, "y_mm": y, "w_mm": w, "h_mm": h, "z": 2,
        "symbology": "code128", "value": value, "module_dots": 2, "human": True, "human_pos": "bottom", "human_pt": 7,
    }


def _qr(oid, x, y, size, value):
    return {
        "id": oid, "type": "qr", "x_mm": x, "y_mm": y, "w_mm": size, "h_mm": size, "z": 2,
        "symbology": "qr", "value": value, "ecc": "M", "module_dots": 2, "qr_mode": "text", "human": False,
    }


def _shape(oid, shape, x, y, w, h):
    return {
        "id": oid, "type": "shape", "shape": shape, "x_mm": x, "y_mm": y, "w_mm": w, "h_mm": h,
        "z": 0, "stroke_mm": 0.3, "color": "black", "fill": "transparent", "radius_mm": 1,
    }


def _build(media_id: str, name: str, category: str, variables: list, objects: list, wide: bool) -> dict:
    doc = blank_document(media_id, name)
    doc["category"] = category
    doc["variables"] = variables
    if not wide:
        # The same blocks were designed for 100 mm. Reflow into the 75 mm width.
        for obj in objects:
            obj["x_mm"] = round(min(obj["x_mm"], 4) * 0.7 + 3, 2) if obj["x_mm"] > 4 else obj["x_mm"]
            obj["w_mm"] = min(obj["w_mm"], 67)
            if obj["type"] == "qr":
                obj["x_mm"] = 52
                obj["w_mm"] = obj["h_mm"] = min(obj["w_mm"], 18)
    doc["objects"] = objects
    return doc


def library() -> list[dict]:
    specs = []

    def add(name, category, variables, objects):
        specs.append((name, category, variables, objects))

    add("Товарная этикетка", "товар",
        [_var("name", "Название", required=True, default="Название товара"), _var("sku", "Артикул", default="ART-001"), _var("price", "Цена", "number", default="100")],
        [_text("n", 3, 2, 94, 12, "{{name}}", 16, True), _text("s", 3, 15, 60, 8, "Артикул {{sku}}", 10), _text("p", 64, 15, 32, 8, "{{price}} ₽", 14, True, "right"), _shape("f", "hline", 3, 25, 94, 1)])
    add("Этикетка с артикулом", "товар",
        [_var("name", "Название", default="Название товара"), _var("sku", "Артикул", required=True, default="ART-001")],
        [_text("n", 3, 4, 94, 12, "{{name}}", 14), _text("s", 3, 20, 94, 18, "{{sku}}", 28, True, "center")])
    add("Этикетка со штрихкодом", "товар",
        [_var("name", "Название", default="Название товара"), _var("barcode", "Штрихкод", "barcode", True, "ART-001")],
        [_text("n", 3, 2, 94, 10, "{{name}}", 13, True), _bar("b", 6, 16, 88, 28, "{{barcode}}")])
    add("Этикетка с QR", "товар",
        [_var("name", "Название", default="Название товара"), _var("qr", "QR", "qr", True, "https://example.com/label")],
        [_text("n", 3, 6, 58, 28, "{{name}}", 16, True), _qr("q", 68, 8, 28, "{{qr}}")])
    add("Складская маркировка", "склад",
        [_var("name", "Название", default="Позиция"), _var("sku", "Артикул", default="ART-001"), _var("barcode", "Штрихкод", "barcode", default="ART-001")],
        [_text("n", 3, 2, 94, 10, "{{name}}", 14, True), _text("s", 3, 13, 94, 8, "{{sku}}", 11), _bar("b", 6, 24, 88, 22, "{{barcode}}")])
    add("Адрес хранения", "склад",
        [_var("description", "Адрес", required=True, default="Стеллаж A / полка 1")],
        [_text("k", 3, 4, 94, 8, "Адрес хранения", 10), _text("a", 3, 14, 94, 28, "{{description}}", 20, True, "center")])
    add("Маркировка коробки", "склад",
        [_var("name", "Содержимое", default="Коробка"), _var("quantity", "Количество", "number", default="1"), _var("barcode", "Штрихкод", "barcode", default="BOX-001")],
        [_text("n", 3, 2, 70, 12, "{{name}}", 14, True), _text("q", 74, 2, 22, 12, "×{{quantity}}", 14, True, "right"), _bar("b", 6, 18, 88, 28, "{{barcode}}")])
    add("Инвентарная наклейка", "учёт",
        [_var("name", "Наименование", default="Оборудование"), _var("serial_number", "Инв. номер", required=True, default="INV-0001")],
        [_text("n", 3, 4, 94, 12, "{{name}}", 14), _text("i", 3, 20, 94, 18, "{{serial_number}}", 18, True, "center")])
    add("Серийный номер", "учёт",
        [_var("serial_number", "Серийный номер", required=True, default="SN-0001"), _var("barcode", "Штрихкод", "barcode", default="SN-0001")],
        [_text("s", 3, 2, 94, 12, "{{serial_number}}", 16, True, "center"), _bar("b", 8, 18, 84, 28, "{{barcode}}")])
    add("Ценник", "товар",
        [_var("name", "Название", default="Название товара"), _var("price", "Цена", "number", True, "100")],
        [_text("n", 3, 3, 94, 14, "{{name}}", 13), _text("p", 3, 18, 94, 24, "{{price}} ₽", 32, True, "center")])
    add("Этикетка с логотипом", "товар",
        [_var("name", "Название", default="Название товара"), _var("company", "Компания", default="Компания")],
        [_shape("logo", "roundrect", 3, 4, 28, 18), _text("c", 34, 4, 62, 8, "{{company}}", 11), _text("n", 34, 14, 62, 12, "{{name}}", 14, True), _text("h", 3, 28, 94, 16, "Место для логотипа слева. Загрузите свой файл.", 9)])
    add("Кабель и оборудование", "товар",
        [_var("name", "Название", default="Кабель HDMI, 2 м"), _var("sku", "Артикул", default="HDMI-2M"), _var("barcode", "Штрихкод", "barcode", default="HDMI-2M")],
        [_text("n", 3, 2, 94, 12, "{{name}}", 13, True), _text("s", 3, 14, 94, 7, "{{sku}}", 10), _bar("b", 6, 23, 88, 24, "{{barcode}}")])
    add("Отправитель и получатель", "адрес",
        [_var("company", "Отправитель", default="Отправитель"), _var("description", "Получатель", default="Получатель")],
        [_text("a", 3, 2, 94, 8, "Отправитель", 9), _text("b", 3, 10, 94, 10, "{{company}}", 12, True), _text("c", 3, 24, 94, 8, "Получатель", 9), _text("d", 3, 32, 94, 14, "{{description}}", 12, True)])
    add("Свободный текст", "текст",
        [_var("description", "Текст", default="Текст этикетки")],
        [_text("t", 4, 6, 92, 38, "{{description}}", 16, False, "left")])
    add("Пустой макет", "пусто", [], [])

    out = []
    for media_id, wide in (("THERMO-ECO-100x50", True), ("THERMO-ECO-75x120", False)):
        for name, category, variables, objects in specs:
            # Fresh copies so the two sizes do not share lists.
            import copy
            doc = _build(media_id, name, category, copy.deepcopy(variables), copy.deepcopy(objects), wide)
            if not wide:
                doc["name"] = name
                # Give the tall roll a vertical stack instead of a crushed wide layout.
                doc["objects"] = _tall(name, objects)
            out.append(doc)
    return out


def _tall(name: str, source: list) -> list:
    """Readable stack for 75×120. Keeps the same fields as the wide template."""
    import copy
    items = copy.deepcopy(source)
    y = 4
    for obj in items:
        obj["x_mm"] = 4
        if obj["type"] == "qr":
            obj["w_mm"] = obj["h_mm"] = 28
            obj["y_mm"] = y
            y += 32
        elif obj["type"] == "barcode":
            obj["w_mm"] = 66
            obj["h_mm"] = 28
            obj["y_mm"] = y
            y += 32
        elif obj["type"] == "shape":
            obj["w_mm"] = 66
            obj["h_mm"] = 16 if obj.get("shape") == "roundrect" else 2
            obj["y_mm"] = y
            y += obj["h_mm"] + 2
        else:
            obj["w_mm"] = 66
            obj["h_mm"] = max(10, min(obj.get("h_mm") or 12, 24))
            obj["y_mm"] = y
            y += obj["h_mm"] + 2
    return items
