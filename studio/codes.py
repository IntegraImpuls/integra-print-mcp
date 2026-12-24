"""Deterministic barcodes. Integer modules only. GS1 DataMatrix is refused."""
from __future__ import annotations

import re

import zxingcpp
from PIL import Image, ImageDraw

from engine.formats import DOTS_PER_MM

FORMATS = {
    "code128": zxingcpp.BarcodeFormat.Code128,
    "code39": zxingcpp.BarcodeFormat.Code39,
    "ean13": zxingcpp.BarcodeFormat.EAN13,
    "ean8": zxingcpp.BarcodeFormat.EAN8,
    "upca": zxingcpp.BarcodeFormat.UPCA,
    "qr": zxingcpp.BarcodeFormat.QRCode,
    "datamatrix": zxingcpp.BarcodeFormat.DataMatrix,
}
LINEAR = {"code128", "code39", "ean13", "ean8", "upca"}
MATRIX = {"qr", "datamatrix"}


def _ean_check(body: str) -> str:
    total = 0
    for index, char in enumerate(reversed(body)):
        digit = int(char)
        total += digit * (3 if index % 2 == 0 else 1)
    return str((10 - (total % 10)) % 10)


def normalize_payload(kind: str, value: str, qr_mode: str = "text") -> tuple[str | None, str | None]:
    text = (value or "").strip()
    if not text:
        return None, "Пустое значение кода."
    if kind == "gs1-datamatrix" or "gs1" in kind:
        return None, "GS1 DataMatrix не включён: нет проверенной передачи служебных разделителей."
    if kind == "code128":
        try:
            text.encode("latin-1")
        except UnicodeEncodeError:
            return None, "Code 128 здесь принимает латиницу, цифры и знаки. Для кириллицы используйте текст рядом."
        if any(ord(ch) < 32 for ch in text):
            return None, "В Code 128 есть недопустимый символ."
        return text, None
    if kind == "code39":
        if not re.fullmatch(r"[0-9A-Z \-\.\$\/\+%]+", text):
            return None, "Code 39: только заглавная латиница, цифры и знаки - . $ / + % пробел."
        return text, None
    if kind == "ean13":
        if not re.fullmatch(r"\d{12,13}", text):
            return None, "EAN-13: 12 цифр без контрольной или 13 с верной контрольной."
        body, check = text[:12], _ean_check(text[:12])
        if len(text) == 13 and text[12] != check:
            return None, "Контрольная цифра EAN-13 не сходится."
        return body, None
    if kind == "ean8":
        if not re.fullmatch(r"\d{7,8}", text):
            return None, "EAN-8: 7 или 8 цифр."
        body, check = text[:7], _ean_check(text[:7])
        if len(text) == 8 and text[7] != check:
            return None, "Контрольная цифра EAN-8 не сходится."
        return body, None
    if kind == "upca":
        if not re.fullmatch(r"\d{11,12}", text):
            return None, "UPC-A: 11 или 12 цифр."
        body, check = text[:11], _ean_check(text[:11])
        if len(text) == 12 and text[11] != check:
            return None, "Контрольная цифра UPC-A не сходится."
        return body, None
    if kind == "qr":
        if qr_mode == "url" and not text.startswith(("http://", "https://")):
            return None, "Ссылка должна начинаться с http:// или https://."
        if qr_mode == "tel":
            digits = re.sub(r"[^\d+]", "", text)
            if len(re.sub(r"\D", "", digits)) < 5:
                return None, "В телефоне мало цифр."
            return "tel:" + digits, None
        if qr_mode == "email":
            if "@" not in text or " " in text:
                return None, "Нужна электронная почта без пробелов."
            return "mailto:" + text, None
        return text, None
    if kind == "datamatrix":
        if "\x1d" in text or text.startswith(("]d2", "]d1")):
            return None, "Служебные разделители маркировки не собираются в этой версии."
        return text, None
    return None, "Неизвестный тип кода."


def _to_1(image) -> Image.Image:
    height, width = image.shape[0], image.shape[1]
    gray = Image.frombytes("L", (width, height), bytes(image))
    return gray.point(lambda p: 0 if p < 128 else 255, mode="1")


def _content_box(img: Image.Image) -> tuple[int, int, int, int]:
    pixels = img.load()
    width, height = img.size
    min_x, min_y, max_x, max_y = width, height, 0, 0
    for y in range(height):
        for x in range(width):
            if pixels[x, y] == 0:
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x)
                max_y = max(max_y, y)
    if max_x < min_x:
        raise ValueError("Код не содержит штрихов.")
    return min_x, min_y, max_x + 1, max_y + 1


def render_code(kind: str, value: str, module_dots: int, box_w: int, box_h: int, ecc: str = "M", qr_mode: str = "text", human: bool = False, human_pt: float = 8, human_pos: str = "bottom", font=None) -> tuple[Image.Image | None, str, str | None]:
    """Return a 1-bit image that fits the box without a fractional module scale."""
    payload, error = normalize_payload(kind, value, qr_mode)
    if error:
        return None, "", error
    module_dots = int(module_dots)
    if module_dots < 2:
        return None, "", "Модуль кода меньше 2 точек принтера."
    try:
        if hasattr(zxingcpp, "create_barcode"):
            kwargs = {"ecLevel": ecc} if kind == "qr" else {}
            barcode = zxingcpp.create_barcode(payload, FORMATS[kind], **kwargs)
            symbol = _to_1(zxingcpp.write_barcode_to_image(barcode, scale=1, add_hrt=False, add_quiet_zones=True))
            encoded = barcode.text or payload
        else:
            # zxing-cpp 2.3 writes the bitmap directly. -1 keeps its minimum quiet zone.
            ec_level = {"L": 1, "M": 2, "Q": 3, "H": 4}.get(ecc, -1) if kind == "qr" else -1
            bitmap = zxingcpp.write_barcode(FORMATS[kind], payload, quiet_zone=-1, ec_level=ec_level)
            symbol = _to_1(bitmap)
            encoded = payload
    except Exception as exc:
        return None, "", f"Код не собран: {exc.__class__.__name__}"
    if kind in MATRIX:
        scaled = symbol.resize((symbol.width * module_dots, symbol.height * module_dots), Image.Resampling.NEAREST)
        if scaled.width > box_w or scaled.height > box_h:
            return None, encoded, "Блок меньше кода с обязательными полями. Увеличьте блок или уменьшите модуль."
        canvas = Image.new("1", (box_w, box_h), 1)
        canvas.paste(scaled, ((box_w - scaled.width) // 2, (box_h - scaled.height) // 2))
        return canvas, encoded, None

    left, top, right, bottom = _content_box(symbol)
    bars = symbol.crop((left, top, right, bottom))
    caption_h = 0
    if human and font is not None:
        caption_h = font.getmetrics()[0] + font.getmetrics()[1] + DOTS_PER_MM
    bar_h = box_h - caption_h - module_dots
    bar_w = bars.width * module_dots
    quiet = module_dots * (10 if kind == "code128" else 10)
    # Quiet zone is already outside the cropped bars. Keep at least 10 modules for linear codes.
    quiet = 10 * module_dots
    needed_w = bar_w + quiet * 2
    if needed_w > box_w or bar_h < 8 * module_dots:
        return None, encoded, "Блок меньше штрихкода со свободными зонами."
    bars = bars.resize((bar_w, bar_h), Image.Resampling.NEAREST)
    canvas = Image.new("1", (box_w, box_h), 1)
    x = (box_w - bar_w) // 2
    y = module_dots if human_pos == "top" else 0
    if human and human_pos == "top":
        y = caption_h
    canvas.paste(bars, (x, y))
    if human and font is not None:
        draw = ImageDraw.Draw(canvas)
        text_w = font.getlength(encoded)
        text_x = max(0, (box_w - text_w) / 2)
        text_y = 0 if human_pos == "top" else y + bar_h + 1
        draw.text((text_x, text_y), encoded, font=font, fill=0)
    return canvas, encoded, None


def decode_image(img: Image.Image) -> list[str]:
    found = zxingcpp.read_barcodes(img.convert("1"), try_rotate=True, is_pure=False)
    return [item.text for item in found if item.valid and item.text]


def decode_formats(img: Image.Image) -> list[str]:
    """Format names actually read from a raster. A model sentence is not a code."""
    found = zxingcpp.read_barcodes(img.convert("L"), try_rotate=True, is_pure=False)
    return [str(item.format).lower() for item in found if item.valid and item.text]
