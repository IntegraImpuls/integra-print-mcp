"""Layout document layout-1. Millimetres in, printer dots only at render time."""
from __future__ import annotations

import copy
import uuid

from engine.formats import FORMATS, get_format

FORMAT_ID = "layout-1"
DOTS = 8
MAX_OBJECTS = 120
TEXT_FONTS = (
    "PT Sans",
    "PT Serif",
    "Noto Sans",
    "Roboto",
    "Liberation Sans",
    "Liberation Serif",
    "Liberation Mono",
    "DejaVu Sans",
    "DejaVu Serif",
    "DejaVu Sans Mono",
)
CODE_KINDS = ("code128", "code39", "ean13", "ean8", "upca", "qr", "datamatrix")
SHAPES = (
    "line",
    "hline",
    "vline",
    "rect",
    "roundrect",
    "square",
    "circle",
    "ellipse",
    "arrow",
    "frame",
    "table",
)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def layout_empty(doc: dict) -> bool:
    """A layout with no visible content must not be sent to a printer."""
    for obj in doc.get("objects") or []:
        if not isinstance(obj, dict) or obj.get("hidden") or obj.get("print") is False:
            continue
        kind = obj.get("type")
        if kind == "text" and str(obj.get("text") or "").strip():
            return False
        if kind in {"barcode", "qr", "datamatrix"} and str(obj.get("value") or "").strip():
            return False
        if kind == "image" and str(obj.get("asset_id") or "").strip():
            return False
        if kind == "shape":
            return False
    return True


def blank_document(media_id: str, name: str = "Новая этикетка") -> dict:
    fmt = get_format(media_id) or FORMATS["THERMO-ECO-75x120"]
    return {
        "format": FORMAT_ID,
        "name": name,
        "media_id": fmt["id"],
        "width_mm": fmt["width_mm"],
        "height_mm": fmt["height_mm"],
        "category": "пусто",
        "variables": [],
        "objects": [],
    }


def _num(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _bool(value) -> bool:
    return bool(value) if not isinstance(value, str) else value.lower() in {"1", "true", "yes", "да"}


def validate_document(raw: dict) -> tuple[dict | None, list[str]]:
    errors: list[str] = []
    if not isinstance(raw, dict):
        return None, ["Макет должен быть объектом."]
    if raw.get("format") not in (None, FORMAT_ID):
        return None, ["Неизвестная версия макета."]
    media_id = str(raw.get("media_id") or "")
    fmt = get_format(media_id)
    if not fmt:
        return None, ["Нужен размер Термо ЭКО 100×50 или 75×120."]
    doc = blank_document(fmt["id"], str(raw.get("name") or "Этикетка")[:120])
    doc["category"] = str(raw.get("category") or "общее")[:40]
    width = _num(raw.get("width_mm"), fmt["width_mm"])
    height = _num(raw.get("height_mm"), fmt["height_mm"])
    if abs(width - fmt["width_mm"]) > 0.2 or abs(height - fmt["height_mm"]) > 0.2:
        errors.append("Размер макета не совпадает с выбранным рулоном.")
    doc["width_mm"] = fmt["width_mm"]
    doc["height_mm"] = fmt["height_mm"]
    variables = []
    seen = set()
    for item in raw.get("variables") or []:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").strip()
        if not key or not key.replace("_", "").isalnum() or key in seen:
            errors.append(f"Некорректная переменная: {key or 'без имени'}.")
            continue
        seen.add(key)
        variables.append({
            "key": key[:40],
            "title": str(item.get("title") or key)[:80],
            "type": item.get("type") if item.get("type") in {"text", "number", "date", "barcode", "qr"} else "text",
            "required": _bool(item.get("required")),
            "default": str(item.get("default") or "")[:500],
            "format": str(item.get("format") or "")[:40],
            "max_length": int(_num(item.get("max_length"), 0)),
            "wrap": _bool(item.get("wrap", True)),
            "autofit": _bool(item.get("autofit")),
        })
    doc["variables"] = variables
    guides = []
    for item in raw.get("guides") or []:
        if not isinstance(item, dict) or item.get("axis") not in {"x", "y"}:
            continue
        guides.append({"axis": item["axis"], "mm": round(_num(item.get("mm")), 3)})
    doc["guides"] = guides[:40]
    objects = []
    for item in raw.get("objects") or []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("type") or "")
        if kind not in {"text", "barcode", "qr", "datamatrix", "image", "shape", "group"}:
            errors.append(f"Неизвестный объект: {kind}.")
            continue
        obj = {
            "id": str(item.get("id") or new_id())[:16],
            "type": kind,
            "x_mm": round(_num(item.get("x_mm")), 3),
            "y_mm": round(_num(item.get("y_mm")), 3),
            "w_mm": round(max(0.125, _num(item.get("w_mm"), 10)), 3),
            "h_mm": round(max(0.125, _num(item.get("h_mm"), 5)), 3),
            "rotation": int(_num(item.get("rotation"), 0)) % 360,
            "locked": _bool(item.get("locked")),
            "hidden": _bool(item.get("hidden")),
            "z": int(_num(item.get("z"), len(objects) + 1)),
            "group_id": str(item.get("group_id") or "")[:16],
            "name": str(item.get("name") or "")[:80],
            "print": True if item.get("print") is None else _bool(item.get("print")),
            "underlay": _bool(item.get("underlay")),
        }
        if kind == "text":
            font = str(item.get("font") or "PT Sans")
            obj.update({
                "text": str(item.get("text") or "")[:2000],
                "font": font if font in TEXT_FONTS or font.startswith("user:") else "PT Sans",
                "size_pt": min(120.0, max(4.0, _num(item.get("size_pt"), 12))),
                "min_pt": min(48.0, max(4.0, _num(item.get("min_pt"), 6))),
                "bold": _bool(item.get("bold")),
                "italic": _bool(item.get("italic")),
                "underline": _bool(item.get("underline")),
                "strike": _bool(item.get("strike")),
                "align": item.get("align") if item.get("align") in {"left", "center", "right", "justify"} else "left",
                "valign": item.get("valign") if item.get("valign") in {"top", "middle", "bottom"} else "top",
                "line_height": min(3.0, max(0.8, _num(item.get("line_height"), 1.15))),
                "letter_spacing_mm": _num(item.get("letter_spacing_mm")),
                "color": "white" if item.get("color") == "white" else "black",
                "fill": item.get("fill") if item.get("fill") in {"transparent", "white", "black"} else "transparent",
                "frame": _bool(item.get("frame")),
                "padding_mm": max(0.0, _num(item.get("padding_mm"))),
                "wrap": _bool(item.get("wrap", True)),
                "autofit": _bool(item.get("autofit")),
            })
        elif kind in {"barcode", "qr", "datamatrix"}:
            symbology = str(item.get("symbology") or ("qr" if kind == "qr" else "datamatrix" if kind == "datamatrix" else "code128"))
            if kind == "barcode" and symbology not in {"code128", "code39", "ean13", "ean8", "upca"}:
                errors.append("Неизвестный тип штрихкода.")
                symbology = "code128"
            if kind == "qr":
                symbology = "qr"
            if kind == "datamatrix":
                symbology = "datamatrix"
            if symbology == "gs1-datamatrix":
                errors.append("GS1 DataMatrix не включён: нет проверенной передачи служебных разделителей.")
            obj.update({
                "symbology": symbology,
                "value": str(item.get("value") or "")[:800],
                "qr_mode": item.get("qr_mode") if item.get("qr_mode") in {"text", "url", "tel", "email"} else "text",
                "ecc": item.get("ecc") if item.get("ecc") in {"L", "M", "Q", "H"} else "M",
                "module_dots": int(min(12, max(2, _num(item.get("module_dots"), 2)))),
                "human": _bool(item.get("human", True if kind == "barcode" else False)),
                "human_pos": "top" if item.get("human_pos") == "top" else "bottom",
                "human_pt": min(24.0, max(6.0, _num(item.get("human_pt"), 8))),
                "padding_mm": max(0.0, _num(item.get("padding_mm"))),
            })
        elif kind == "image":
            obj.update({
                "asset_id": str(item.get("asset_id") or "")[:40],
                "fit": item.get("fit") if item.get("fit") in {"contain", "cover", "actual"} else "contain",
                "crop": item.get("crop") if isinstance(item.get("crop"), dict) else None,
                "flip_x": _bool(item.get("flip_x")),
                "flip_y": _bool(item.get("flip_y")),
                "brightness": min(2.0, max(0.2, _num(item.get("brightness"), 1))),
                "contrast": min(2.0, max(0.2, _num(item.get("contrast"), 1))),
                "threshold": int(min(255, max(1, _num(item.get("threshold"), 160)))),
                "invert": _bool(item.get("invert")),
                "dither": _bool(item.get("dither")),
                "dither_mode": item.get("dither_mode") if item.get("dither_mode") in {"none", "floyd", "bayer"} else ("floyd" if _bool(item.get("dither")) else "none"),
                "remove_white": _bool(item.get("remove_white")),
                "keep_gray": _bool(item.get("keep_gray")),
            })
        elif kind == "shape":
            shape = str(item.get("shape") or "rect")
            if shape not in SHAPES:
                errors.append(f"Неизвестная фигура: {shape}.")
                shape = "rect"
            obj.update({
                "shape": shape,
                "stroke_mm": min(5.0, max(0.125, _num(item.get("stroke_mm"), 0.25))),
                "color": "white" if item.get("color") == "white" else "black",
                "fill": item.get("fill") if item.get("fill") in {"transparent", "white", "black"} else "transparent",
                "radius_mm": max(0.0, _num(item.get("radius_mm"))),
                "opacity": min(1.0, max(0.0, _num(item.get("opacity"), 1))),
                "rows": int(min(12, max(1, _num(item.get("rows"), 2)))),
                "cols": int(min(8, max(1, _num(item.get("cols"), 2)))),
            })
        elif kind == "group":
            obj["members"] = [str(x)[:16] for x in (item.get("members") or [])][:40]
        objects.append(obj)
    if len(objects) > MAX_OBJECTS:
        errors.append(f"В макете больше {MAX_OBJECTS} объектов.")
        objects = objects[:MAX_OBJECTS]
    doc["objects"] = objects
    return doc, errors


def substitute(text: str, data: dict, variables: list[dict]) -> tuple[str, list[str]]:
    """Replace {{key}} only. Unknown tokens stay visible and are reported."""
    warnings = []
    out = str(text or "")
    values = {str(k): "" if v is None else str(v) for k, v in (data or {}).items()}
    declared = []
    seen = set()
    for var in variables or []:
        key = str(var.get("key") or "")
        if not key or key in seen:
            continue
        declared.append(var)
        seen.add(key)
    for key in values:
        if key not in seen:
            declared.append({"key": key})
            seen.add(key)
    for var in declared:
        key = var["key"]
        token = "{{" + key + "}}"
        if token not in out:
            continue
        raw = values.get(key, var.get("default") or "")
        if var.get("max_length") and len(raw) > int(var["max_length"]):
            warnings.append(f"«{var.get('title') or key}» длиннее допустимого.")
        if var.get("required") and not str(raw).strip():
            warnings.append(f"Заполните поле «{var.get('title') or key}».")
        out = out.replace(token, str(raw))
    if "{{" in out and "}}" in out:
        warnings.append("В макете осталась незаполненная переменная.")
    return out, warnings


def clone(doc: dict) -> dict:
    return copy.deepcopy(doc)
