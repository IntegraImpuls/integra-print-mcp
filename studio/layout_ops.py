"""Deterministic label geometry for MCP drafts.

The model names the intent. Coordinates, alignment and box sizes are computed
here. Unknown fields are rejected instead of being dropped.
"""
from __future__ import annotations

from studio.model import TEXT_FONTS, new_id

LINE_FIELDS = {
    "text", "size_pt", "bold", "italic", "x_mm", "y_mm", "w_mm", "h_mm",
    "align", "valign", "font", "autofit", "min_pt", "line_height",
    "padding_mm", "letter_spacing_mm", "color",
}
OP_FIELDS = {
    "add_text": LINE_FIELDS | {"op"},
    "add_qr": {"op", "value", "corner", "x_mm", "y_mm", "w_mm", "h_mm", "ecc"},
    "add_barcode": {"op", "value", "corner", "x_mm", "y_mm", "w_mm", "h_mm", "symbology", "human"},
    "add_logo": {"op", "name", "corner", "x_mm", "y_mm", "w_mm", "h_mm"},
    "move": {"op", "object_id", "type", "x_mm", "y_mm", "dx_mm", "dy_mm"},
    "style": {
        "op", "object_id", "type", "bold", "italic", "size_pt", "text", "align", "valign",
        "font", "autofit", "min_pt", "line_height", "padding_mm", "color",
    },
    "center": {"op", "object_id", "object_ids", "type", "axis"},
    "align": {"op", "object_id", "object_ids", "type", "edge"},
    "distribute": {"op", "object_ids", "axis", "gap_mm"},
    "autofit": {"op", "object_id", "object_ids", "type", "fill"},
    "resize": {"op", "object_id", "type", "x_mm", "y_mm", "w_mm", "h_mm"},
    "duplicate": {"op", "object_id", "type", "dx_mm", "dy_mm", "copies"},
}
ALIGN = {"left", "center", "right"}
VALIGN = {"top", "middle", "bottom"}
SAFE_MARGIN = 4.0


def unsupported(fields: dict, allowed: set[str]) -> str | None:
    extra = sorted(set(fields) - allowed)
    if not extra:
        return None
    return "Параметр не поддерживается: " + ", ".join(extra) + "."


def _num(value, default: float | None = None) -> float | None:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _font(value) -> str | None:
    font = str(value or "PT Sans")
    if font in TEXT_FONTS:
        return font
    return None


def text_object(line: dict, x: float, y: float, w: float, h: float) -> dict | str:
    problem = unsupported(line, LINE_FIELDS)
    if problem:
        return problem
    font = _font(line.get("font"))
    if font is None:
        return "Шрифт не поддерживается: " + str(line.get("font")) + "."
    align = line.get("align") or "left"
    valign = line.get("valign") or "top"
    if align not in ALIGN:
        return "Выравнивание текста не поддерживается: " + str(align) + "."
    if valign not in VALIGN:
        return "Вертикальное выравнивание не поддерживается: " + str(valign) + "."
    color = line.get("color") or "black"
    if color not in {"black", "white"}:
        return "Цвет текста не поддерживается: " + str(color) + "."
    size = _num(line.get("size_pt"), 12.0)
    if size is None:
        return "size_pt должен быть числом."
    return {
        "id": new_id(),
        "type": "text",
        "text": str(line.get("text") or "")[:500],
        "x_mm": round(x, 3),
        "y_mm": round(y, 3),
        "w_mm": round(max(1.0, w), 3),
        "h_mm": round(max(1.0, h), 3),
        "size_pt": size,
        "min_pt": _num(line.get("min_pt"), 7.0) or 7.0,
        "bold": bool(line.get("bold")),
        "italic": bool(line.get("italic")),
        "font": font,
        "align": align,
        "valign": valign,
        "line_height": _num(line.get("line_height"), 1.15) or 1.15,
        "letter_spacing_mm": _num(line.get("letter_spacing_mm"), 0.0) or 0.0,
        "padding_mm": max(0.0, _num(line.get("padding_mm"), 0.0) or 0.0),
        "color": color,
        "wrap": True,
        "autofit": bool(line.get("autofit")),
    }


def stack_lines(doc: dict, lines: list, cursor_y: float) -> str | None:
    y = cursor_y
    for line in lines:
        if isinstance(line, str):
            line = {"text": line}
        if not isinstance(line, dict):
            return "Строка макета должна быть объектом."
        height = _num(line.get("h_mm"), max(8.0, float(line.get("size_pt") or 12) * 0.5))
        width = _num(line.get("w_mm"), doc["width_mm"] - 4)
        x = _num(line.get("x_mm"), 2.0)
        if "y_mm" in line:
            y = _num(line.get("y_mm"), y)
        obj = text_object(line, x or 2.0, y or 2.0, width or 10.0, height or 8.0)
        if isinstance(obj, str):
            return obj
        doc["objects"].append(obj)
        y = obj["y_mm"] + obj["h_mm"] + 1.0
    return None


def layout_spec(doc: dict, spec: dict) -> str | None:
    """Place a vertical stack in the safe area. The server owns the geometry."""
    if not isinstance(spec, dict):
        return "layout должен быть объектом."
    problem = unsupported(spec, {"placement", "margin_mm", "gap_mm", "lines"})
    if problem:
        return problem
    placement = str(spec.get("placement") or "center")
    if placement != "center":
        return "Размещение не поддерживается: " + placement + ". Сейчас сервер считает placement=center."
    lines = spec.get("lines")
    if not isinstance(lines, list) or not lines:
        return "В layout нужен непустой список lines."
    if len(lines) > 8:
        return "В одном макете по намерению не больше 8 строк."
    margin = _num(spec.get("margin_mm"), SAFE_MARGIN)
    gap = _num(spec.get("gap_mm"), 2.0)
    if margin is None or gap is None or margin < 0 or gap < 0:
        return "Поля и интервал должны быть числами не меньше нуля."
    if margin * 2 >= doc["width_mm"] or margin * 2 >= doc["height_mm"]:
        return "Поля больше самой этикетки."
    inner_w = doc["width_mm"] - margin * 2
    inner_h = doc["height_mm"] - margin * 2
    weights = []
    cleaned = []
    for line in lines:
        if isinstance(line, str):
            line = {"text": line}
        if not isinstance(line, dict):
            return "Строка layout должна быть объектом."
        if not str(line.get("text") or "").strip():
            return "Пустую строку в layout сервер не размещает."
        role = str(line.get("role") or "")
        if role and role not in {"primary", "secondary", "body"}:
            return "Роль строки не поддерживается: " + role + ". Допустимы primary, secondary и body."
        weight = 1.6 if role == "primary" or (role == "" and line.get("bold")) else 1.0
        weights.append(weight)
        cleaned.append(line)
    usable = inner_h - gap * (len(cleaned) - 1)
    if usable <= len(cleaned):
        return "Для этих строк не хватает высоты этикетки."
    total = sum(weights)
    y = margin
    for line, weight in zip(cleaned, weights):
        height = usable * weight / total
        placed = dict(line)
        placed.pop("role", None)
        placed["align"] = "center"
        placed["valign"] = "middle"
        placed["autofit"] = True
        placed.setdefault("min_pt", 8)
        obj = text_object(placed, margin, y, inner_w, height)
        if isinstance(obj, str):
            return obj
        doc["objects"].append(obj)
        y += height + gap
    return None


def _ids(op: dict) -> list[str]:
    found = []
    if op.get("object_id"):
        found.append(str(op["object_id"]))
    extra = op.get("object_ids")
    if isinstance(extra, list):
        found.extend(str(item) for item in extra if item)
    return found


def _targets(doc: dict, op: dict) -> list[dict] | str:
    wanted = _ids(op)
    objects = doc.get("objects") or []
    if wanted:
        chosen = []
        for item in wanted:
            hit = next((obj for obj in objects if obj.get("id") == item), None)
            if hit is None:
                return "Объект не найден: " + item + "."
            chosen.append(hit)
        return chosen
    kind = str(op.get("type") or "")
    pool = [obj for obj in objects if not kind or obj.get("type") == kind]
    if len(pool) < 1:
        return "Нет объектов для этой операции."
    return pool


def _inside(doc: dict, obj: dict) -> str | None:
    if obj["x_mm"] < -0.05 or obj["y_mm"] < -0.05:
        return "Объект выходит за край этикетки."
    if obj["x_mm"] + obj["w_mm"] > doc["width_mm"] + 0.05:
        return "Объект выходит за край этикетки."
    if obj["y_mm"] + obj["h_mm"] > doc["height_mm"] + 0.05:
        return "Объект выходит за край этикетки."
    return None


def overlaps(doc: dict) -> list[str]:
    boxes = [obj for obj in doc.get("objects") or [] if not obj.get("hidden")]
    found = []
    for index, left in enumerate(boxes):
        for right in boxes[index + 1:]:
            if left["x_mm"] + left["w_mm"] <= right["x_mm"] + 0.2:
                continue
            if right["x_mm"] + right["w_mm"] <= left["x_mm"] + 0.2:
                continue
            if left["y_mm"] + left["h_mm"] <= right["y_mm"] + 0.2:
                continue
            if right["y_mm"] + right["h_mm"] <= left["y_mm"] + 0.2:
                continue
            found.append(left.get("id", "") + "+" + right.get("id", ""))
    return found


def move_object(doc: dict, target: dict, op: dict) -> str | None:
    absolute_x = "x_mm" in op
    absolute_y = "y_mm" in op
    relative_x = "dx_mm" in op
    relative_y = "dy_mm" in op
    if absolute_x and relative_x:
        return "Для оси X укажите либо x_mm, либо dx_mm."
    if absolute_y and relative_y:
        return "Для оси Y укажите либо y_mm, либо dy_mm."
    if not any((absolute_x, absolute_y, relative_x, relative_y)):
        return "В move нужны координаты: x_mm и y_mm или dx_mm и dy_mm."
    if absolute_x:
        value = _num(op.get("x_mm"))
        if value is None:
            return "x_mm должен быть числом."
        target["x_mm"] = round(value, 3)
    elif relative_x:
        value = _num(op.get("dx_mm"))
        if value is None:
            return "dx_mm должен быть числом."
        target["x_mm"] = round(float(target["x_mm"]) + value, 3)
    if absolute_y:
        value = _num(op.get("y_mm"))
        if value is None:
            return "y_mm должен быть числом."
        target["y_mm"] = round(value, 3)
    elif relative_y:
        value = _num(op.get("dy_mm"))
        if value is None:
            return "dy_mm должен быть числом."
        target["y_mm"] = round(float(target["y_mm"]) + value, 3)
    return _inside(doc, target)


def center_objects(doc: dict, chosen: list[dict], axis: str) -> str | None:
    if axis not in {"h", "v", "both"}:
        return "Ось center не поддерживается: " + axis + "."
    left = min(obj["x_mm"] for obj in chosen)
    top = min(obj["y_mm"] for obj in chosen)
    right = max(obj["x_mm"] + obj["w_mm"] for obj in chosen)
    bottom = max(obj["y_mm"] + obj["h_mm"] for obj in chosen)
    dx = dy = 0.0
    if axis in {"h", "both"}:
        dx = (doc["width_mm"] - (right - left)) / 2 - left
    if axis in {"v", "both"}:
        dy = (doc["height_mm"] - (bottom - top)) / 2 - top
    for obj in chosen:
        obj["x_mm"] = round(obj["x_mm"] + dx, 3)
        obj["y_mm"] = round(obj["y_mm"] + dy, 3)
        problem = _inside(doc, obj)
        if problem:
            return problem
    return None


def align_objects(doc: dict, chosen: list[dict], edge: str) -> str | None:
    if edge not in {"left", "right", "top", "bottom", "center_h", "center_v"}:
        return "Край align не поддерживается: " + edge + "."
    if edge == "left":
        mark = min(obj["x_mm"] for obj in chosen)
        for obj in chosen:
            obj["x_mm"] = round(mark, 3)
    elif edge == "right":
        mark = max(obj["x_mm"] + obj["w_mm"] for obj in chosen)
        for obj in chosen:
            obj["x_mm"] = round(mark - obj["w_mm"], 3)
    elif edge == "top":
        mark = min(obj["y_mm"] for obj in chosen)
        for obj in chosen:
            obj["y_mm"] = round(mark, 3)
    elif edge == "bottom":
        mark = max(obj["y_mm"] + obj["h_mm"] for obj in chosen)
        for obj in chosen:
            obj["y_mm"] = round(mark - obj["h_mm"], 3)
    elif edge == "center_h":
        mark = sum(obj["x_mm"] + obj["w_mm"] / 2 for obj in chosen) / len(chosen)
        for obj in chosen:
            obj["x_mm"] = round(mark - obj["w_mm"] / 2, 3)
    else:
        mark = sum(obj["y_mm"] + obj["h_mm"] / 2 for obj in chosen) / len(chosen)
        for obj in chosen:
            obj["y_mm"] = round(mark - obj["h_mm"] / 2, 3)
    for obj in chosen:
        problem = _inside(doc, obj)
        if problem:
            return problem
    return None


def distribute_objects(doc: dict, chosen: list[dict], axis: str, gap: float | None) -> str | None:
    if axis not in {"h", "v"}:
        return "Ось distribute не поддерживается: " + axis + "."
    if len(chosen) < 2:
        return "Для распределения нужны минимум два объекта."
    key = "x_mm" if axis == "h" else "y_mm"
    size = "w_mm" if axis == "h" else "h_mm"
    ordered = sorted(chosen, key=lambda obj: obj[key])
    if gap is None:
        start = ordered[0][key]
        end = ordered[-1][key] + ordered[-1][size]
        free = end - start - sum(obj[size] for obj in ordered)
        step = free / (len(ordered) - 1)
        if step < -0.05:
            return "Объекты не распределяются: они шире выбранного промежутка."
    else:
        start = ordered[0][key]
        step = gap
    cursor = start
    for obj in ordered:
        obj[key] = round(cursor, 3)
        problem = _inside(doc, obj)
        if problem:
            return problem
        cursor += obj[size] + (step if gap is not None else step)
    return None


def apply_style(target: dict, op: dict) -> str | None:
    if "bold" in op:
        target["bold"] = bool(op.get("bold"))
    if "italic" in op:
        target["italic"] = bool(op.get("italic"))
    if "size_pt" in op:
        size = _num(op.get("size_pt"))
        if size is None:
            return "size_pt должен быть числом."
        target["size_pt"] = size
    if "text" in op:
        target["text"] = str(op.get("text") or "")[:500]
    if "align" in op:
        if op.get("align") not in ALIGN:
            return "Выравнивание текста не поддерживается: " + str(op.get("align")) + "."
        target["align"] = op["align"]
    if "valign" in op:
        if op.get("valign") not in VALIGN:
            return "Вертикальное выравнивание не поддерживается: " + str(op.get("valign")) + "."
        target["valign"] = op["valign"]
    if "font" in op:
        font = _font(op.get("font"))
        if font is None:
            return "Шрифт не поддерживается: " + str(op.get("font")) + "."
        target["font"] = font
    if "autofit" in op:
        target["autofit"] = bool(op.get("autofit"))
    if "min_pt" in op:
        target["min_pt"] = _num(op.get("min_pt"), 7.0)
    if "line_height" in op:
        target["line_height"] = _num(op.get("line_height"), 1.15)
    if "padding_mm" in op:
        target["padding_mm"] = max(0.0, _num(op.get("padding_mm"), 0.0) or 0.0)
    if "color" in op:
        if op.get("color") not in {"black", "white"}:
            return "Цвет текста не поддерживается: " + str(op.get("color")) + "."
        target["color"] = op["color"]
    return None
