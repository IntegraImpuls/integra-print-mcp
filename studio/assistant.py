"""Layout helper. A model may propose a document. It cannot print or write TSPL."""
from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path

from engine.formats import get_format
from studio.model import blank_document, validate_document

FORBIDDEN_KEYS = {"tspl", "raw", "command", "bytes", "print", "execute", "cups", "payload", "payload_b64"}


def _media_from_prompt(prompt: str) -> str:
    if re.search(r"100\s*[×xх]\s*50", prompt, re.IGNORECASE):
        return "THERMO-ECO-100x50"
    if re.search(r"75\s*[×xх]\s*120", prompt, re.IGNORECASE):
        return "THERMO-ECO-75x120"
    return ""


def _clone(current: dict | None, roll: str, media: str = "") -> dict:
    if current:
        return json.loads(json.dumps(current))
    return blank_document(media or roll or "THERMO-ECO-75x120", "Черновик помощника")


def _texts(doc: dict):
    return [obj for obj in doc.get("objects") or [] if obj.get("type") == "text"]


def apply_rules(prompt: str, current: dict | None, roll: str, called: bool = False) -> dict:
    """Deterministic draft. The note says whether the model was called."""
    low = prompt.lower()
    media = _media_from_prompt(prompt) or (current or {}).get("media_id") or roll or "THERMO-ECO-75x120"
    doc = _clone(current, roll, media)
    if not current:
        doc["media_id"] = media
        fmt_wide = media.endswith("100x50")
        doc["width_mm"] = 100 if fmt_wide else 75
        doc["height_mm"] = 50 if fmt_wide else 120
    notes = []
    if "qr" in low and "прав" in low and "верх" in low:
        for obj in doc.get("objects") or []:
            if obj.get("type") == "qr":
                obj["x_mm"] = round(doc["width_mm"] - obj["w_mm"] - 3, 3)
                obj["y_mm"] = 3
                notes.append("QR перенесён в правый верхний угол.")
        if not notes:
            doc.setdefault("objects", []).append({
                "id": "qr-assistant", "type": "qr", "x_mm": doc["width_mm"] - 25, "y_mm": 3,
                "w_mm": 22, "h_mm": 22, "z": 5, "symbology": "qr", "value": "{{qr}}",
                "ecc": "M", "module_dots": 3, "human": False,
            })
            notes.append("Добавлен QR в правый верхний угол.")
    if "по центру" in low and "назван" in low:
        for obj in _texts(doc):
            if "name" in str(obj.get("text")) or obj.get("id", "").startswith("n"):
                obj["align"] = "center"
                obj["x_mm"] = round((doc["width_mm"] - obj["w_mm"]) / 2, 3)
                notes.append("Название выровнено по центру.")
    if "увелич" in low and "назван" in low:
        percent = 20
        found = re.search(r"(\d+)\s*процент", low)
        if found:
            percent = int(found.group(1))
        for obj in _texts(doc):
            if "name" in str(obj.get("text")) or "назван" in str(obj.get("text")).lower() or obj.get("id") in {"n", "name"}:
                obj["size_pt"] = round(min(72, float(obj.get("size_pt") or 12) * (1 + percent / 100)), 2)
                notes.append("Размер названия изменён.")
    if "уменьш" in low and ("описан" in low or "логотип" in low):
        for obj in doc.get("objects") or []:
            if "логотип" in low and obj.get("type") == "image":
                obj["w_mm"] = round(max(8, obj["w_mm"] * 0.8), 3)
                obj["h_mm"] = round(max(8, obj["h_mm"] * 0.8), 3)
                notes.append("Логотип уменьшен.")
            if "описан" in low and obj.get("type") == "text" and "description" in str(obj.get("text")):
                obj["size_pt"] = max(6, float(obj.get("size_pt") or 12) - 2)
                notes.append("Описание уменьшено.")
    if "штрихкод" in low and "артикул" in low:
        sku = ""
        for var in doc.get("variables") or []:
            if var.get("key") == "sku":
                sku = var.get("default") or ""
        doc.setdefault("objects", []).append({
            "id": "bar-assistant", "type": "barcode", "x_mm": 4, "y_mm": max(4, doc["height_mm"] - 24),
            "w_mm": min(70, doc["width_mm"] - 8), "h_mm": 18, "z": 6,
            "symbology": "code128", "value": "{{sku}}" if sku or any(v.get("key") == "sku" for v in doc.get("variables") or []) else "{{barcode}}",
            "module_dots": 2, "human": True, "human_pos": "bottom", "human_pt": 8,
        })
        notes.append("Добавлен штрихкод по артикулу.")
    if not current and ("кабел" in low or "hdmi" in low or "этикет" in low):
        sku = ""
        match = re.search(r"артикул\s+([A-Za-z0-9][A-Za-z0-9\-_.]{1,40})", prompt, re.IGNORECASE)
        if match:
            sku = match.group(1)
        title = "Кабель"
        named = re.search(r"для\s+(.+?)(?:,|\.|артикул|$)", prompt, re.IGNORECASE)
        if named:
            title = named.group(1).strip(" .")[:80]
        wide = media.endswith("100x50")
        doc = blank_document(media, title[:40] or "Черновик помощника")
        doc["variables"] = [
            {"key": "name", "title": "Название", "type": "text", "required": True, "default": title, "format": "", "max_length": 120, "wrap": True, "autofit": True},
            {"key": "sku", "title": "Артикул", "type": "text", "required": bool(sku), "default": sku, "format": "", "max_length": 40, "wrap": False, "autofit": False},
        ]
        doc["objects"] = [
            {"id": "name", "type": "text", "name": "Название", "x_mm": 3, "y_mm": 3, "w_mm": 94 if wide else 68, "h_mm": 12, "z": 1, "text": "{{name}}", "font": "PT Sans", "size_pt": 16, "bold": True, "align": "center" if "по центру" in low else "left", "valign": "middle", "wrap": True, "color": "black", "fill": "transparent", "autofit": True, "min_pt": 8},
        ]
        if "штрихкод" in low or sku:
            doc["variables"].append({"key": "barcode", "title": "Штрихкод", "type": "barcode", "required": True, "default": sku or "ART-001", "format": "", "max_length": 40, "wrap": False, "autofit": False})
            doc["objects"].append({"id": "barcode", "type": "barcode", "name": "Штрихкод", "x_mm": 4, "y_mm": 22 if wide else 78, "w_mm": 64, "h_mm": 20, "z": 2, "symbology": "code128", "value": "{{barcode}}", "module_dots": 2, "human": True, "human_pos": "bottom", "human_pt": 8})
        notes.append("Собран новый черновик.")
    checked, errors = validate_document(doc)
    return {
        "document": checked,
        "source": "rules",
        "status": "rules",
        "print_executed": False,
        "missing_fields": [],
        "warnings": errors,
        "note": (
            "Настроенная модель уже вызывалась. Её макет не принят, дальше сработали правила студии. На принтер ничего не отправлено. "
            if called else
            "Локальная обработка правилами студии. Модель не вызывалась и ничего не напечатала. "
        ) + " ".join(notes),
    }


_TYPE_ALIASES = {
    "text": "text", "label": "text", "string": "text", "textbox": "text", "title": "text",
    "текст": "text", "надпись": "text", "название": "text",
    "qr": "qr", "qrcode": "qr", "qr_code": "qr", "qr-code": "qr",
    "barcode": "barcode", "code128": "barcode", "code39": "barcode", "ean13": "barcode", "ean8": "barcode", "upca": "barcode",
    "штрихкод": "barcode",
    "datamatrix": "datamatrix", "data_matrix": "datamatrix", "data-matrix": "datamatrix",
    "image": "image", "img": "image", "logo": "image", "picture": "image", "изображение": "image", "логотип": "image",
    "shape": "shape", "rect": "shape", "rectangle": "shape", "line": "shape", "ellipse": "shape", "circle": "shape",
    "фигура": "shape", "линия": "shape",
    "group": "group", "группа": "group",
}


def _as_mm(value, limit_mm: float) -> float:
    number = float(value)
    if limit_mm and abs(number) > max(limit_mm * 1.5, 80):
        return number / 8.0
    return number


def _coerce_object(item, width_mm: float, height_mm: float) -> dict | None:
    if not isinstance(item, dict):
        return None
    nested = item.get("object") if isinstance(item.get("object"), dict) else None
    src = dict(nested or item)
    raw_type = str(src.get("type") or src.get("kind") or src.get("object_type") or "").strip().lower().replace(" ", "")
    kind = _TYPE_ALIASES.get(raw_type)
    if not kind:
        if src.get("text") or src.get("content") or src.get("label"):
            kind = "text"
        elif src.get("symbology") in {"qr", "datamatrix"} or "qr" in raw_type:
            kind = "qr" if "matrix" not in raw_type else "datamatrix"
        elif src.get("value") or src.get("barcode"):
            kind = "barcode"
        else:
            return None
    src["type"] = kind
    width_limit = width_mm or 100
    height_limit = height_mm or 120
    for source, target, limit in (
        ("x", "x_mm", width_limit), ("left", "x_mm", width_limit), ("x_mm", "x_mm", width_limit),
        ("y", "y_mm", height_limit), ("top", "y_mm", height_limit), ("y_mm", "y_mm", height_limit),
        ("w", "w_mm", width_limit), ("width", "w_mm", width_limit), ("width_mm", "w_mm", width_limit), ("w_mm", "w_mm", width_limit),
        ("h", "h_mm", height_limit), ("height", "h_mm", height_limit), ("height_mm", "h_mm", height_limit), ("h_mm", "h_mm", height_limit),
    ):
        if source in src and src.get(source) not in (None, ""):
            try:
                src[target] = _as_mm(src[source], limit)
            except (TypeError, ValueError):
                pass
    if kind == "text" and not src.get("text"):
        src["text"] = str(src.get("content") or src.get("label") or src.get("value") or "")
    if kind in {"barcode", "qr", "datamatrix"} and not src.get("value"):
        src["value"] = str(src.get("data") or src.get("content") or src.get("text") or "")
    if kind == "barcode" and not src.get("symbology"):
        src["symbology"] = "ean13" if raw_type == "ean13" else "code128"
    if kind == "shape" and not src.get("shape"):
        src["shape"] = "ellipse" if raw_type in {"ellipse", "circle"} else "line" if raw_type in {"line", "линия"} else "rect"
    return src


def _object_list(document: dict) -> list:
    for key in ("objects", "elements", "items", "layers", "children"):
        value = document.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            return list(value.values())
    return []


def _normalize_op(op) -> dict:
    if isinstance(op, str):
        return {"op": op}
    if not isinstance(op, dict):
        return {}
    if op.get("op"):
        return op
    for key in ("move", "resize", "set_text", "set_font", "add_text", "add_qr", "add_barcode"):
        if isinstance(op.get(key), dict):
            merged = {"op": key}
            merged.update(op[key])
            return merged
    return op


def _strip(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Ответ модели не является объектом.")
    if FORBIDDEN_KEYS.intersection(payload):
        raise ValueError("Модель прислала запрещённое поле.")
    return payload


def _dot(mm: float) -> float:
    """Printer dot on the 203 dpi grid. Do not use tspl.mm_to_dots for coordinates."""
    return round(float(mm) * 8) / 8


def _anchor_xy(width: float, height: float, w: float, h: float, anchor: str) -> tuple[float, float]:
    margin = 3.0
    name = str(anchor or "top-right").lower().replace("_", "-")
    aliases = {
        "прав-верх": "top-right", "topright": "top-right", "right-top": "top-right",
        "лев-верх": "top-left", "topleft": "top-left", "left-top": "top-left",
        "прав-низ": "bottom-right", "bottomright": "bottom-right",
        "лев-низ": "bottom-left", "bottomleft": "bottom-left",
        "центр": "center", "centre": "center",
    }
    name = aliases.get(name, name)
    if name == "top-left":
        return margin, margin
    if name == "bottom-right":
        return width - w - margin, height - h - margin
    if name == "bottom-left":
        return margin, height - h - margin
    if name == "center":
        return (width - w) / 2, (height - h) / 2
    return width - w - margin, margin


def _find_obj(document: dict, ident: str):
    token = str(ident or "")
    for obj in document.get("objects") or []:
        if obj.get("id") == token or obj.get("name") == token:
            return obj
    return None


def execute_tools(document: dict, tools: list) -> list[str]:
    """Apply named placements. The caller calculated no millimetres; this function does."""
    notes = []
    width = float(document.get("width_mm") or 75)
    height = float(document.get("height_mm") or 120)
    document.setdefault("objects", [])
    for raw in tools:
        tool = raw if isinstance(raw, dict) else {}
        name = str(tool.get("name") or tool.get("tool") or tool.get("op") or "")
        if name == "place_qr":
            size = _dot(tool.get("size_mm") or 22)
            x, y = _anchor_xy(width, height, size, size, tool.get("anchor") or "top-right")
            document["objects"].append({
                "id": tool.get("id") or "qr-tool", "type": "qr", "name": "QR",
                "x_mm": _dot(x), "y_mm": _dot(y), "w_mm": size, "h_mm": size, "z": 8,
                "symbology": "qr", "value": str(tool.get("value") or "{{qr}}"),
                "ecc": "M", "module_dots": 3, "human": False,
            })
            notes.append(f"place_qr {tool.get('anchor') or 'top-right'}")
        elif name == "place_barcode":
            w = _dot(min(width - 8, float(tool.get("w_mm") or 64)))
            h = _dot(float(tool.get("h_mm") or 18))
            x, y = _anchor_xy(width, height, w, h, tool.get("anchor") or "bottom-left")
            document["objects"].append({
                "id": tool.get("id") or "bar-tool", "type": "barcode", "name": "Штрихкод",
                "x_mm": _dot(x), "y_mm": _dot(y), "w_mm": w, "h_mm": h, "z": 8,
                "symbology": str(tool.get("symbology") or "code128"),
                "value": str(tool.get("value") or "{{barcode}}"),
                "module_dots": 2, "human": True, "human_pos": "bottom", "human_pt": 8,
            })
            notes.append(f"place_barcode {tool.get('anchor') or 'bottom-left'}")
        elif name == "add_text":
            w = _dot(min(width - 6, float(tool.get("w_mm") or width - 6)))
            h = _dot(float(tool.get("h_mm") or 12))
            x, y = _anchor_xy(width, height, w, h, tool.get("anchor") or "top-left")
            document["objects"].append({
                "id": tool.get("id") or "text-tool", "type": "text", "name": "Текст",
                "x_mm": _dot(x), "y_mm": _dot(y), "w_mm": w, "h_mm": h, "z": 4,
                "text": str(tool.get("text") or "{{name}}"), "font": str(tool.get("font") or "PT Sans"),
                "size_pt": float(tool.get("size_pt") or 14), "bold": bool(tool.get("bold")),
                "align": str(tool.get("align") or "left"), "valign": "middle", "wrap": True,
                "color": "black", "fill": "transparent", "autofit": True, "min_pt": 8,
            })
            notes.append("add_text")
        elif name == "align_center":
            target = _find_obj(document, tool.get("id") or "")
            if target:
                target["x_mm"] = _dot((width - float(target.get("w_mm") or 10)) / 2)
                target["align"] = "center"
                notes.append("align_center " + str(target.get("id")))
        elif name == "place_relative":
            target = _find_obj(document, tool.get("id") or "")
            other = _find_obj(document, tool.get("of") or "")
            if target and other:
                gap = _dot(tool.get("gap_mm") or 2)
                side = str(tool.get("side") or "right")
                if side == "left":
                    target["x_mm"] = _dot(float(other["x_mm"]) - gap - float(target.get("w_mm") or 0))
                    target["y_mm"] = _dot(other["y_mm"])
                elif side == "below":
                    target["x_mm"] = _dot(other["x_mm"])
                    target["y_mm"] = _dot(float(other["y_mm"]) + float(other.get("h_mm") or 0) + gap)
                elif side == "above":
                    target["x_mm"] = _dot(other["x_mm"])
                    target["y_mm"] = _dot(float(other["y_mm"]) - gap - float(target.get("h_mm") or 0))
                else:
                    target["x_mm"] = _dot(float(other["x_mm"]) + float(other.get("w_mm") or 0) + gap)
                    target["y_mm"] = _dot(other["y_mm"])
                notes.append("place_relative " + side)
        elif name == "set_font":
            target = _find_obj(document, tool.get("id") or "")
            if target and target.get("type") == "text":
                if tool.get("font"):
                    target["font"] = str(tool["font"])
                if tool.get("size_pt"):
                    target["size_pt"] = float(tool["size_pt"])
                notes.append("set_font")
        elif name == "resize":
            target = _find_obj(document, tool.get("id") or "")
            if target:
                if tool.get("w_mm"):
                    target["w_mm"] = _dot(tool["w_mm"])
                if tool.get("h_mm"):
                    target["h_mm"] = _dot(tool["h_mm"])
                notes.append("resize")
        elif name == "move":
            target = _find_obj(document, tool.get("id") or "")
            if target and tool.get("anchor"):
                x, y = _anchor_xy(width, height, float(target.get("w_mm") or 10), float(target.get("h_mm") or 8), tool["anchor"])
                target["x_mm"] = _dot(x)
                target["y_mm"] = _dot(y)
                notes.append("move " + str(tool.get("anchor")))
        elif name == "set_variable":
            key = str(tool.get("key") or "")
            for var in document.get("variables") or []:
                if var.get("key") == key:
                    var["default"] = str(tool.get("value") or "")
                    notes.append("set_variable " + key)
    return notes


def _tool_list(payload: dict) -> list:
    if isinstance(payload.get("tools"), list):
        return payload["tools"]
    if isinstance(payload.get("tool"), dict):
        return [payload["tool"]]
    if isinstance(payload.get("tool"), str):
        return [{"name": payload["tool"], **{k: v for k, v in payload.items() if k != "tool"}}]
    return []


def _apply_ops(document: dict, ops: list) -> dict:
    document.setdefault("objects", [])
    for raw_op in ops:
        op = _normalize_op(raw_op)
        if not op:
            continue
        kind = str(op.get("op") or "")
        target = next((obj for obj in document.get("objects") or [] if obj.get("id") == op.get("id")), None)
        if kind == "move" and target:
            target["x_mm"] = op.get("x_mm", target["x_mm"])
            target["y_mm"] = op.get("y_mm", target["y_mm"])
        elif kind == "resize" and target:
            target["w_mm"] = op.get("w_mm", target["w_mm"])
            target["h_mm"] = op.get("h_mm", target["h_mm"])
        elif kind == "set_text" and target:
            target["text"] = str(op.get("text") or target.get("text") or "")
        elif kind == "set_font" and target:
            if "size_pt" in op:
                target["size_pt"] = op["size_pt"]
            if "align" in op:
                target["align"] = op["align"]
        elif kind == "add_text":
            document["objects"].append(op.get("object") or op)
        elif kind == "add_qr":
            document["objects"].append({"type": "qr", "symbology": "qr", **(op.get("object") or {k: v for k, v in op.items() if k != "op"})})
        elif kind == "add_barcode":
            document["objects"].append({"type": "barcode", "symbology": op.get("symbology") or "code128", **(op.get("object") or {k: v for k, v in op.items() if k not in {"op", "symbology"}})})
    return document


def _missing_intent(prompt: str, objects: list) -> list[str]:
    low = (prompt or "").lower()
    types = {str(obj.get("type") or "") for obj in objects}
    missing = []
    asks_add = bool(re.search(r"размест|добав|постав|созда", low))
    if asks_add and re.search(r"\bqr\b", low) and "qr" not in types:
        missing.append("нет QR")
    if asks_add and "штрихкод" in low and "barcode" not in types:
        missing.append("нет штрихкода")
    return missing


def _from_model_payload(payload: dict, current: dict | None, roll: str, prompt: str = "") -> dict:
    payload = _strip(payload)
    tools = _tool_list(payload)
    if tools:
        document = _clone(current, roll)
        if not get_format(str(document.get("media_id") or "")):
            document["media_id"] = roll or "THERMO-ECO-75x120"
        fmt = get_format(document["media_id"])
        document["width_mm"] = fmt["width_mm"]
        document["height_mm"] = fmt["height_mm"]
        notes = execute_tools(document, tools)
        if not notes:
            raise ValueError("Модель назвала функцию, но сервер не смог её выполнить.")
        checked, errors = validate_document(document)
        if checked is None:
            raise ValueError("Функция не прошла проверку макета: " + "; ".join(errors[:3]))
        return {
            "document": checked,
            "source": "instrument",
            "status": "instrument",
            "print_executed": False,
            "missing_fields": payload.get("missing_fields") or [],
            "warnings": errors,
            "tool_notes": notes,
            "note": "Модель выбрала функцию (" + ", ".join(notes) + "). Координаты рассчитал сервер по точкам принтера. Это не самостоятельный геометрический ответ модели. На принтер не отправлено.",
        }
    if isinstance(payload.get("document"), dict):
        document = payload["document"]
    elif isinstance(payload.get("ops"), list) or isinstance(payload.get("objects"), list):
        document = _clone(current, roll)
        if isinstance(payload.get("objects"), list):
            document["objects"] = payload["objects"]
    else:
        raise ValueError("В ответе модели нет макета.")
    if isinstance(payload.get("ops"), list):
        document = _apply_ops(document, payload["ops"])
    if isinstance(document, dict):
        document["format"] = "layout-1"
        if not get_format(str(document.get("media_id") or "")):
            document["media_id"] = roll or "THERMO-ECO-75x120"
        fmt = get_format(document["media_id"])
        document["width_mm"] = fmt["width_mm"]
        document["height_mm"] = fmt["height_mm"]
        document.setdefault("name", "Черновик помощника")
        fitted = []
        raw_items = _object_list(document)
        for obj in raw_items:
            coerced = _coerce_object(obj, fmt["width_mm"], fmt["height_mm"])
            if not coerced:
                continue
            coerced["w_mm"] = min(float(coerced.get("w_mm") or 10), fmt["width_mm"] - 1)
            coerced["h_mm"] = min(float(coerced.get("h_mm") or 8), fmt["height_mm"] - 1)
            coerced["x_mm"] = min(max(0.0, float(coerced.get("x_mm") or 0)), max(0.0, fmt["width_mm"] - coerced["w_mm"]))
            coerced["y_mm"] = min(max(0.0, float(coerced.get("y_mm") or 0)), max(0.0, fmt["height_mm"] - coerced["h_mm"]))
            fitted.append(coerced)
        document["objects"] = fitted
        sample_keys = []
        if raw_items and isinstance(raw_items[0], dict):
            sample_keys = sorted(raw_items[0].keys())[:12]
        document["_model_debug"] = {"raw": len(raw_items), "keys": sample_keys}
    checked, errors = validate_document(document) if isinstance(document, dict) else (None, ["Макет не объект."])
    if isinstance(checked, dict):
        checked.pop("_model_debug", None)
    debug = document.get("_model_debug", {}) if isinstance(document, dict) else {}
    if checked is None or not checked.get("objects"):
        top = ",".join(list(payload)[:8])
        raise ValueError(
            "Макет модели пустой или не прошёл проверку. "
            f"поля={top} объектов={debug.get('raw', 0)} ключи={','.join(debug.get('keys') or [])} "
            f"ошибки={'; '.join(errors[:3])}"
        )
    missing = _missing_intent(prompt, checked.get("objects") or [])
    if missing:
        raise ValueError("Макет модели не выполнил просьбу: " + ", ".join(missing) + ".")
    return {
        "document": checked,
        "source": "model",
        "status": "model",
        "print_executed": False,
        "missing_fields": payload.get("missing_fields") or [],
        "warnings": errors,
        "note": "Ответ настроенной модели проверен сервером. На принтер он не отправлен. Состав: "
        + ", ".join(f"{obj.get('type')} ({obj.get('x_mm')}, {obj.get('y_mm')}) мм" for obj in checked["objects"][:8]),
    }


def raster_gap(prompt: str, document: dict) -> str:
    """Reject a model layout whose requested code is absent from the raster."""
    low = (prompt or "").lower()
    asks_add = bool(re.search(r"размест|добав|постав|созда", low))
    asks_qr = asks_add and bool(re.search(r"\bqr\b", low))
    asks_bar = asks_add and "штрихкод" in low
    if not asks_qr and not asks_bar:
        return ""
    from studio.codes import decode_formats
    from studio.render import render_document
    root = Path(__file__).resolve().parents[1]
    if asks_qr and "прав" in low and "верх" in low:
        width = float(document.get("width_mm") or 75)
        placed = False
        for obj in document.get("objects") or []:
            if obj.get("type") != "qr":
                continue
            right = float(obj.get("x_mm") or 0) + float(obj.get("w_mm") or 0)
            if float(obj.get("y_mm") or 99) <= 12 and right >= width - 6:
                placed = True
        if not placed:
            return "QR не в правом верхнем углу"
    image, _report = render_document(document, {}, root / "static" / "fonts", lambda _asset: None, root / "var" / "user-fonts")
    formats = " ".join(decode_formats(image))
    if asks_qr and "qr" not in formats:
        return "на растре нет читаемого QR"
    if asks_bar and not any(token in formats for token in ("code128", "code39", "ean", "upc")):
        return "на растре нет читаемого штрихкода"
    return ""


def ask_model(prompt: str, current: dict | None, roll: str) -> dict | None:
    """Checked model proposal, or None when the assistant cannot be reached."""
    url = os.environ.get("INTEGRA_PRINT_ASSISTANT_URL", "").strip()
    key_file = os.environ.get("INTEGRA_PRINT_ASSISTANT_KEY_FILE", "").strip()
    if not url or not key_file or not os.path.isfile(key_file):
        return None, ""
    key = open(key_file, encoding="utf-8").read().strip()
    if not key:
        return None, ""
    brief = []
    if current:
        brief.append("Текущий макет " + str(current.get("media_id")) + " " + str(current.get("width_mm")) + "x" + str(current.get("height_mm")) + " мм.")
        for obj in (current.get("objects") or [])[:40]:
            brief.append(json.dumps({k: obj.get(k) for k in ("id", "type", "name", "x_mm", "y_mm", "w_mm", "h_mm", "text", "value", "size_pt", "align")}, ensure_ascii=False))
    body = {
        "model": os.environ.get("INTEGRA_PRINT_ASSISTANT_MODEL", "local-assistant"),
        "temperature": 0.1,
        "max_tokens": int(os.environ.get("INTEGRA_PRINT_ASSISTANT_MAX_TOKENS", "700")),
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": "Верни только JSON. Для размещения предпочитай tools без координат: {tools:[{name,anchor,id,of,side,gap_mm,text,value,font,size_pt,key}], note}. Имена: place_qr, place_barcode, add_text, align_center, place_relative, set_font, resize, move, set_variable. anchor: top-right, top-left, bottom-right, bottom-left, center. Координаты в миллиметрах не вычисляй: их считает сервер. Если tools не подходят, верни {document, note}. document.format=layout-1, media_id только THERMO-ECO-75x120 или THERMO-ECO-100x50. Не пиши TSPL, не печатай, не выдумывай артикул. Если данных нет, добавь missing_fields."},
            {"role": "user", "content": (prompt[:1500] + "\n" + "\n".join(brief))[:3500]},
        ],
    }
    request = urllib.request.Request(
        url.rstrip("/") + "/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        timeout = int(os.environ.get("INTEGRA_PRINT_ASSISTANT_TIMEOUT", "40"))
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = json.loads(response.read().decode())
        content = raw["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[-1].rsplit("```", 1)[0]
        return _from_model_payload(json.loads(content), current, roll, prompt), ""
    except Exception as exc:
        return None, str(exc)[:180]


def propose(prompt: str, current: dict | None, roll: str) -> dict:
    model, reason = ask_model(prompt, current, roll)
    if model:
        return model
    rules = apply_rules(prompt, current, roll, called=bool(reason))
    if reason:
        rules["note"] = "Настроенная модель не дала пригодный макет (" + reason + "). " + rules["note"]
        rules["model_error"] = reason
        rules["status"] = "rules"
    return rules


def probe() -> dict:
    """Say whether the model API answers. Do not include the key."""
    url = os.environ.get("INTEGRA_PRINT_ASSISTANT_URL", "").strip()
    key_file = os.environ.get("INTEGRA_PRINT_ASSISTANT_KEY_FILE", "").strip()
    if not url or not key_file or not os.path.isfile(key_file):
        return {"status": "rules", "label": "Локальная обработка правилами", "model": False}
    try:
        request = urllib.request.Request(url.rstrip("/") + "/v1/models", method="GET")
        with urllib.request.urlopen(request, timeout=3) as response:
            ok = response.status < 500
    except Exception as exc:
        code = getattr(exc, "code", None)
        ok = code in {401, 403, 200}
    if ok:
        return {"status": "connected", "label": "Помощник подключён", "model": True}
    return {"status": "unavailable", "label": "Помощник недоступен", "model": False}
