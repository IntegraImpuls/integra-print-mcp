"""Server raster. One millimetre is 8 dots. SHIFT is not applied here."""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from engine.formats import DOTS_PER_MM, DPI
from studio.codes import decode_image, render_code
from studio.model import substitute

FONT_FILES = {
    "PT Sans": ("PTSans-Regular.ttf", "PTSans-Bold.ttf", "PTSans-Italic.ttf", "PTSans-BoldItalic.ttf"),
    "PT Serif": ("PTSerif-Regular.ttf", "PTSerif-Bold.ttf", "PTSerif-Italic.ttf", "PTSerif-Regular.ttf"),
    "Noto Sans": ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf", "NotoSans-Regular.ttf", "NotoSans-Bold.ttf"),
    "Roboto": ("Roboto-Regular.ttf", "Roboto-Bold.ttf", "Roboto-Regular.ttf", "Roboto-Bold.ttf"),
    "Liberation Sans": ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf", "LiberationSans-Italic.ttf", "LiberationSans-BoldItalic.ttf"),
    "Liberation Serif": ("LiberationSerif-Regular.ttf", "LiberationSerif-Bold.ttf", "LiberationSerif-Italic.ttf", "LiberationSerif-BoldItalic.ttf"),
    "Liberation Mono": ("LiberationMono-Regular.ttf", "LiberationMono-Bold.ttf", "LiberationMono-Italic.ttf", "LiberationMono-BoldItalic.ttf"),
    "DejaVu Sans": ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    "DejaVu Serif": ("DejaVuSerif.ttf", "DejaVuSerif.ttf", "DejaVuSerif.ttf", "DejaVuSerif.ttf"),
    "DejaVu Sans Mono": ("DejaVuSansMono.ttf", "DejaVuSansMono.ttf", "DejaVuSansMono.ttf", "DejaVuSansMono.ttf"),
}


def dots(mm: float) -> int:
    return int(round(float(mm) * DOTS_PER_MM))


def pt_to_px(size_pt: float) -> int:
    return max(1, int(round(float(size_pt) * DPI / 72.0)))


def font_path(fonts_dir: Path, family: str, bold: bool, italic: bool, user_fonts: Path | None = None) -> Path:
    if family.startswith("user:") and user_fonts:
        return user_fonts / family.split(":", 1)[1]
    names = FONT_FILES.get(family) or FONT_FILES["PT Sans"]
    index = (2 if italic else 0) + (1 if bold else 0)
    return fonts_dir / names[index]


def load_font(fonts_dir: Path, family: str, size_pt: float, bold: bool, italic: bool, user_fonts: Path | None = None) -> ImageFont.FreeTypeFont:
    path = font_path(fonts_dir, family, bold, italic, user_fonts)
    if not path.is_file():
        path = fonts_dir / "PTSans-Regular.ttf"
    return ImageFont.truetype(str(path), pt_to_px(size_pt))


def _wrap(text: str, font, max_width: int, letter_px: int) -> list[str]:
    def width(sample: str) -> float:
        if letter_px:
            return sum(font.getlength(ch) + letter_px for ch in sample)
        return font.getlength(sample)

    lines: list[str] = []
    for paragraph in str(text).split("\n"):
        words = paragraph.split(" ") if paragraph else [""]
        current = ""
        for word in words:
            trial = word if not current else current + " " + word
            if width(trial) <= max_width or not current:
                if width(word) > max_width:
                    if current:
                        lines.append(current)
                        current = ""
                    buf = ""
                    for char in word:
                        if width(buf + char) <= max_width or not buf:
                            buf += char
                        else:
                            lines.append(buf)
                            buf = char
                    current = buf
                else:
                    current = trial
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines or [""]


def _draw_line(draw, xy, text, font, fill, letter_px: int):
    if not letter_px:
        draw.text(xy, text, font=font, fill=fill)
        return
    x, y = xy
    for char in text:
        draw.text((x, y), char, font=font, fill=fill)
        x += font.getlength(char) + letter_px


def _aabb(x, y, w, h, rotation: int) -> tuple[int, int, int, int]:
    if rotation % 180 == 0:
        return x, y, w, h
    if rotation % 90 == 0:
        cx, cy = x + w / 2, y + h / 2
        return int(round(cx - h / 2)), int(round(cy - w / 2)), h, w
    rad = math.radians(rotation)
    cx, cy = x + w / 2, y + h / 2
    corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    pts = [((px - cx) * math.cos(rad) - (py - cy) * math.sin(rad) + cx,
            (px - cx) * math.sin(rad) + (py - cy) * math.cos(rad) + cy) for px, py in corners]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return int(math.floor(min(xs))), int(math.floor(min(ys))), int(math.ceil(max(xs) - min(xs))), int(math.ceil(max(ys) - min(ys)))


def _rotate(img: Image.Image, rotation: int) -> Image.Image:
    turn = int(rotation) % 360
    if turn == 0:
        return img
    if turn == 90:
        return img.transpose(Image.Transpose.ROTATE_90)
    if turn == 180:
        return img.transpose(Image.Transpose.ROTATE_180)
    if turn == 270:
        return img.transpose(Image.Transpose.ROTATE_270)
    spun = img.convert("L").rotate(-turn, expand=True, fillcolor=255, resample=Image.Resampling.BICUBIC)
    return spun.point(lambda p: 0 if p < 140 else 255, mode="1")


def _paste(canvas: Image.Image, sprite: Image.Image, x: int, y: int) -> None:
    if sprite.mode != "1":
        sprite = sprite.convert("1")
    canvas.paste(sprite, (x, y))


def render_text_sprite(obj: dict, text: str, fonts_dir: Path, user_fonts: Path | None = None) -> tuple[Image.Image, bool]:
    w, h = dots(obj["w_mm"]), dots(obj["h_mm"])
    pad = dots(obj.get("padding_mm") or 0)
    size = float(obj.get("size_pt") or 12)
    overflow = False
    sprite = Image.new("1", (max(1, w), max(1, h)), 1)
    floor = float(obj.get("min_pt") or 6)
    while True:
        font = load_font(fonts_dir, obj.get("font") or "PT Sans", size, obj.get("bold"), obj.get("italic"), user_fonts)
        letter_px = dots(obj.get("letter_spacing_mm") or 0)
        inner_w = max(1, w - pad * 2)
        inner_h = max(1, h - pad * 2)
        lines = _wrap(text, font, inner_w, letter_px) if obj.get("wrap", True) else str(text).split("\n")
        ascent, descent = font.getmetrics()
        line_px = max(1, int(round((ascent + descent) * float(obj.get("line_height") or 1.15))))
        used = line_px * len(lines)
        too_wide = any(_text_width(font, line, letter_px) > inner_w + 1 for line in lines)
        if used <= inner_h and not too_wide:
            overflow = False
            break
        overflow = True
        if not obj.get("autofit") or size <= floor + 0.01:
            break
        size = max(floor, round(size - 0.5, 2))
    draw = ImageDraw.Draw(sprite)
    fill_name = obj.get("fill") or "transparent"
    ink = 1 if obj.get("color") == "white" else 0
    if fill_name == "black":
        draw.rectangle((0, 0, w - 1, h - 1), fill=0)
    elif fill_name == "white":
        draw.rectangle((0, 0, w - 1, h - 1), fill=1)
    valign = obj.get("valign") or "top"
    if valign == "middle":
        top = pad + max(0, (inner_h - used) // 2)
    elif valign == "bottom":
        top = pad + max(0, inner_h - used)
    else:
        top = pad
    for index, line in enumerate(lines):
        if top + index * line_px >= h:
            overflow = True
            break
        line_w = _text_width(font, line, letter_px)
        align = obj.get("align") or "left"
        if align == "center":
            left = pad + max(0, (inner_w - line_w) / 2)
        elif align == "right":
            left = pad + max(0, inner_w - line_w)
        else:
            left = pad
        y = top + index * line_px
        _draw_line(draw, (left, y), line, font, ink, letter_px)
        if obj.get("underline"):
            draw.line((left, y + ascent + 1, left + line_w, y + ascent + 1), fill=ink)
        if obj.get("strike"):
            draw.line((left, y + ascent * 0.6, left + line_w, y + ascent * 0.6), fill=ink)
    if obj.get("frame"):
        draw.rectangle((0, 0, w - 1, h - 1), outline=ink)
    return sprite, overflow


def _text_width(font, text: str, letter_px: int) -> float:
    if letter_px:
        return sum(font.getlength(ch) + letter_px for ch in text)
    return font.getlength(text)


def render_shape(obj: dict) -> Image.Image:
    w, h = max(1, dots(obj["w_mm"])), max(1, dots(obj["h_mm"]))
    if obj.get("shape") in {"square", "circle"}:
        side = min(w, h)
        w = h = side
    img = Image.new("1", (w, h), 1)
    if float(obj.get("opacity") if obj.get("opacity") is not None else 1) < 0.5:
        return img
    draw = ImageDraw.Draw(img)
    ink = 0 if obj.get("color") != "white" else 1
    stroke = max(1, dots(obj.get("stroke_mm") or 0.25))
    fill = None
    if obj.get("fill") == "black":
        fill = 0
    elif obj.get("fill") == "white":
        fill = 1
    shape = obj.get("shape") or "rect"
    box = (stroke // 2, stroke // 2, w - 1 - stroke // 2, h - 1 - stroke // 2)
    if shape in {"rect", "square", "frame"}:
        draw.rectangle(box, outline=ink, width=stroke, fill=None if shape == "frame" else fill)
    elif shape == "roundrect":
        radius = dots(obj.get("radius_mm") or 1)
        draw.rounded_rectangle(box, radius=radius, outline=ink, width=stroke, fill=fill)
    elif shape in {"ellipse", "circle"}:
        draw.ellipse(box, outline=ink, width=stroke, fill=fill)
    elif shape in {"line", "hline"}:
        y = h // 2
        draw.line((0, y, w - 1, y), fill=ink, width=stroke)
    elif shape == "vline":
        x = w // 2
        draw.line((x, 0, x, h - 1), fill=ink, width=stroke)
    elif shape == "arrow":
        y = h // 2
        head = max(stroke * 3, h // 3)
        draw.line((0, y, max(0, w - head), y), fill=ink, width=stroke)
        draw.polygon([(w - 1, y), (w - head, y - head // 2), (w - head, y + head // 2)], fill=ink)
    elif shape == "table":
        draw.rectangle(box, outline=ink, width=stroke)
        rows = int(obj.get("rows") or 2)
        cols = int(obj.get("cols") or 2)
        for i in range(1, rows):
            y = box[1] + (box[3] - box[1]) * i // rows
            draw.line((box[0], y, box[2], y), fill=ink, width=stroke)
        for i in range(1, cols):
            x = box[0] + (box[2] - box[0]) * i // cols
            draw.line((x, box[1], x, box[3]), fill=ink, width=stroke)
    return img


def _bayer(img: Image.Image, threshold: int) -> Image.Image:
    gray = img.convert("L")
    matrix = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)
    pixels = gray.load()
    for y in range(gray.height):
        for x in range(gray.width):
            level = pixels[x, y] + (matrix[(y % 4) * 4 + (x % 4)] - 8) * 8
            pixels[x, y] = 0 if level < threshold else 255
    return gray.convert("1", dither=Image.Dither.NONE)


def prepare_asset(path: Path, obj: dict, box: tuple[int, int]) -> Image.Image:
    img = Image.open(path).convert("RGB")
    crop = obj.get("crop") or {}
    if crop:
        width, height = img.size
        left = int(width * float(crop.get("x", 0)))
        top = int(height * float(crop.get("y", 0)))
        right = int(width * float(crop.get("w", 1)))
        bottom = int(height * float(crop.get("h", 1)))
        img = img.crop((left, top, max(left + 1, left + right), max(top + 1, top + bottom)))
    if obj.get("flip_x"):
        img = ImageOps.mirror(img)
    if obj.get("flip_y"):
        img = ImageOps.flip(img)
    img = ImageEnhance.Brightness(img).enhance(float(obj.get("brightness") or 1))
    img = ImageEnhance.Contrast(img).enhance(float(obj.get("contrast") or 1))
    target_w, target_h = box
    fit = obj.get("fit") or "contain"
    if fit == "actual":
        scale = 1
    elif fit == "cover":
        scale = max(target_w / img.width, target_h / img.height)
    else:
        scale = min(target_w / img.width, target_h / img.height)
    new_size = (max(1, int(round(img.width * scale))), max(1, int(round(img.height * scale))))
    img = img.resize(new_size, Image.Resampling.NEAREST if scale >= 1 else Image.Resampling.BOX)
    mode = obj.get("dither_mode") or ("floyd" if obj.get("dither") else "none")
    if obj.get("remove_white"):
        img = img.point(lambda p: 255 if p >= 245 else p)
    threshold = int(obj.get("threshold") or 160)
    if mode == "floyd":
        plate = img.convert("1", dither=Image.Dither.FLOYDSTEINBERG)
    elif mode == "bayer":
        plate = _bayer(img, threshold)
    else:
        plate = img.convert("L").point(lambda p: 0 if p < threshold else 255, mode="1")
    if obj.get("invert"):
        plate = ImageOps.invert(plate.convert("L")).convert("1")
    canvas = Image.new("1", (target_w, target_h), 1)
    canvas.paste(plate, ((target_w - plate.width) // 2, (target_h - plate.height) // 2))
    return canvas


def render_document(doc: dict, data: dict | None, fonts_dir: Path, asset_path, user_fonts: Path | None = None) -> tuple[Image.Image, dict]:
    width, height = dots(doc["width_mm"]), dots(doc["height_mm"])
    canvas = Image.new("1", (width, height), 1)
    warnings: list[str] = []
    errors: list[str] = []
    expected: list[tuple[str, str]] = []
    boxes = []
    for obj in sorted(doc.get("objects") or [], key=lambda item: item.get("z") or 0):
        if obj.get("hidden") or obj.get("type") == "group" or obj.get("print") is False:
            continue
        x, y = dots(obj["x_mm"]), dots(obj["y_mm"])
        sprite = None
        if obj["type"] == "text":
            text, notes = substitute(obj.get("text") or "", data or {}, doc.get("variables") or [])
            warnings.extend(notes)
            sprite, overflow = render_text_sprite(obj, text, fonts_dir, user_fonts)
            if overflow:
                warnings.append("Текст не помещается в блок. Печать такого макета остановлена.")
                errors.append(f"overflow:{obj['id']}")
        elif obj["type"] in {"barcode", "qr", "datamatrix"}:
            if obj["type"] in {"qr", "datamatrix"} and int(obj.get("rotation") or 0) % 90 != 0:
                errors.append(f"angle:{obj['id']}")
                warnings.append("QR и Data Matrix поворачиваются только на 90 градусов.")
                continue
            value, notes = substitute(obj.get("value") or "", data or {}, doc.get("variables") or [])
            warnings.extend(notes)
            font = load_font(fonts_dir, "PT Sans", obj.get("human_pt") or 8, False, False)
            sprite, encoded, error = render_code(
                obj.get("symbology") or obj["type"],
                value,
                int(obj.get("module_dots") or 2),
                dots(obj["w_mm"]),
                dots(obj["h_mm"]),
                obj.get("ecc") or "M",
                obj.get("qr_mode") or "text",
                bool(obj.get("human")),
                float(obj.get("human_pt") or 8),
                obj.get("human_pos") or "bottom",
                font,
            )
            if error or sprite is None:
                errors.append(f"code:{obj['id']}")
                warnings.append(error or "Код не собран.")
                continue
            expected.append((obj["id"], encoded))
        elif obj["type"] == "image":
            path = asset_path(obj.get("asset_id") or "")
            if not path:
                warnings.append("В блоке изображения нет файла.")
                errors.append(f"image:{obj['id']}")
                continue
            sprite = prepare_asset(Path(path), obj, (dots(obj["w_mm"]), dots(obj["h_mm"])))
        elif obj["type"] == "shape":
            sprite = render_shape(obj)
        if sprite is None:
            continue
        sprite = _rotate(sprite, int(obj.get("rotation") or 0))
        ax, ay, aw, ah = _aabb(x, y, dots(obj["w_mm"]), dots(obj["h_mm"]), int(obj.get("rotation") or 0))
        # Paste using the rotated sprite's own size, centered on the unrotated box.
        cx = x + dots(obj["w_mm"]) / 2
        cy = y + dots(obj["h_mm"]) / 2
        px = int(round(cx - sprite.width / 2))
        py = int(round(cy - sprite.height / 2))
        if px < 0 or py < 0 or px + sprite.width > width or py + sprite.height > height:
            errors.append(f"bounds:{obj['id']}")
            warnings.append("Объект выходит за край этикетки.")
        _paste(canvas, sprite, px, py)
        boxes.append({"id": obj["id"], "type": obj["type"], "x": px, "y": py, "w": sprite.width, "h": sprite.height})
    collisions = []
    code_boxes = [box for box in boxes if any(item["id"] == box["id"] and item["type"] in {"barcode", "qr", "datamatrix"} for item in doc.get("objects") or [])]
    for code_box in code_boxes:
        for other in boxes:
            if other["id"] == code_box["id"]:
                continue
            if _intersects(code_box, other):
                collisions.append((code_box["id"], other["id"]))
    if collisions:
        errors.append("collision")
        warnings.append("Объект заходит на штрихкод или QR. Перед печатью разведите их.")
    decoded = decode_image(canvas) if expected else []
    code_report = []
    for object_id, text in expected:
        ok = text in decoded
        code_report.append({"id": object_id, "expected": text, "ok": ok})
        if not ok:
            errors.append(f"decode:{object_id}")
            warnings.append("Сервер не прочитал код с готового растра. Печать остановлена.")
    # A code value must not be invented: expected text has to be present in the substituted source.
    report = {
        "warnings": list(dict.fromkeys(warnings)),
        "errors": errors,
        "codes": code_report,
        "collisions": collisions,
        "width": width,
        "height": height,
        "decoded": decoded,
    }
    return canvas, report


def _intersects(a: dict, b: dict) -> bool:
    return not (a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"])
