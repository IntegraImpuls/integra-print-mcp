"""TSPL2 helpers for TSC TE200, 203 dpi / 8 dots per mm.

Native TSPL TEXT fonts are Latin. Cyrillic and layout go through BITMAP.
Barcodes and QR in the bitmap are produced by python-barcode and qrcode.
Direct thermal: SET RIBBON OFF. Gap/density start from TSC factory defaults
until office rolls are measured.
"""
from __future__ import annotations

from engine.formats import DOTS_PER_MM, DPI, PRINTER_FACTORY


def mm_to_dots(mm: float, dpi: int = DPI) -> int:
    del dpi  # corporate canvas is 8 dots/mm (TSC 203 dpi programming)
    return max(1, int(round(float(mm) * DOTS_PER_MM)))


# TE200 OVERWRITE (BITMAP mode 0), confirmed on the development printer:
# bit 0 prints a black dot, bit 1 prints a white dot.
# TSC TSPL/TSPL2 Programming Manual (2014), BITMAP example, draws the
# sample shape with 1-bits and the background with 0-bits. That figure is
# the opposite of what this TE200 printed. The encoder follows the printer.
# PIL mode "1": 0 = black, 255 = white. Command text is not inverted.
PRINTER_BIT_BLACK = 0
PRINTER_BIT_WHITE = 1


def _pack_1bit(img) -> bytes:
    """Pack a 1-bit PIL image into TSPL BITMAP bytes, MSB first, row-major."""
    img = img.convert("1")
    width, height = img.size
    pixels = img.load()
    width_bytes = (width + 7) // 8
    out = bytearray(width_bytes * height)
    for y in range(height):
        for x in range(width):
            if pixels[x, y] != 0:
                byte_i = y * width_bytes + (x // 8)
                out[byte_i] |= 0x80 >> (x % 8)
    return bytes(out)


def parse_bitmap(job: bytes) -> tuple[int, int, int, int, int, bytes]:
    """Return x, y, width_bytes, height, mode, payload from a finished TSPL job."""
    marker = b"BITMAP "
    start = job.find(marker)
    if start < 0:
        raise ValueError("BITMAP command missing")
    pos = start + len(marker)
    fields: list[bytes] = []
    buf = bytearray()
    while len(fields) < 5:
        if pos >= len(job):
            raise ValueError("BITMAP header truncated")
        char = job[pos:pos + 1]
        pos += 1
        if char == b",":
            fields.append(bytes(buf))
            buf.clear()
        else:
            buf += char
    width_bytes = int(fields[2])
    height = int(fields[3])
    nbytes = width_bytes * height
    payload = job[pos:pos + nbytes]
    if len(payload) != nbytes:
        raise ValueError(f"BITMAP payload {len(payload)} != {nbytes}")
    return int(fields[0]), int(fields[1]), width_bytes, height, int(fields[4]), payload


def bitmap_to_image(job: bytes, width: int, height: int):
    """Decode the BITMAP payload with TE200 OVERWRITE semantics. No mirror."""
    from PIL import Image

    x, y, width_bytes, packed_h, mode, payload = parse_bitmap(job)
    if mode != 0:
        raise ValueError(f"BITMAP mode {mode}, expected OVERWRITE 0")
    if (x, y) != (0, 0):
        raise ValueError(f"BITMAP origin {x},{y}")
    if packed_h != height or width_bytes * 8 < width:
        raise ValueError(f"BITMAP size {width_bytes * 8}x{packed_h} != {width}x{height}")
    img = Image.new("1", (width, height), 1)
    pixels = img.load()
    for row in range(height):
        for col in range(width):
            byte_i = row * width_bytes + (col // 8)
            bit = (payload[byte_i] >> (7 - (col % 8))) & 1
            # 0 black, 1 white. Do not flip a second time.
            pixels[col, row] = 0 if bit == PRINTER_BIT_BLACK else 255
    return img


def bitmap_tspl(img, x: int = 0, y: int = 0) -> bytes:
    width, height = img.size
    width_bytes = (width + 7) // 8
    data = _pack_1bit(img)
    header = f"BITMAP {x},{y},{width_bytes},{height},0,".encode("ascii")
    return header + data + b"\r\n"


def build_label_job(
    img,
    width_mm: float,
    height_mm: float,
    copies: int,
    gap_mm: float | None = None,
    density: int | None = None,
    direction: int | None = None,
    speed_ips: float | None = None,
    offset_x_mm: float | None = None,
    offset_y_mm: float | None = None,
    shift_x_dots: int | None = None,
    shift_y_dots: int | None = None,
    omit_gap: bool = False,
    home_before_print: bool = False,
) -> bytes:
    copies = int(copies)
    if copies < 1 or copies > 50:
        raise ValueError("copies must be 1..50")
    fac = PRINTER_FACTORY
    gap_mm = fac["gap_mm"] if gap_mm is None else float(gap_mm)
    density = fac["density"] if density is None else int(density)
    direction = fac["direction"] if direction is None else int(direction)
    speed_ips = fac["speed_ips"] if speed_ips is None else float(speed_ips)
    offset_x_mm = fac["offset_x_mm"] if offset_x_mm is None else float(offset_x_mm)
    offset_y_mm = fac["offset_y_mm"] if offset_y_mm is None else float(offset_y_mm)
    shift_x = fac["shift_x_dots"] if shift_x_dots is None else int(shift_x_dots)
    shift_y = fac["shift_y_dots"] if shift_y_dots is None else int(shift_y_dots)
    density = max(0, min(15, density))
    speed_ips = max(1, min(6, speed_ips))
    # 200/203 dpi SHIFT range is one inch. Do not send OFFSET with SHIFT.
    if shift_x < -203 or shift_x > 203 or shift_y < -203 or shift_y > 203:
        raise ValueError("SHIFT is outside ±203 dots")
    ref_x = mm_to_dots(offset_x_mm) if offset_x_mm else 0
    ref_y = mm_to_dots(offset_y_mm) if offset_y_mm else 0
    lines = [
        "SET RIBBON OFF",
        f"SIZE {width_mm:g} mm, {height_mm:g} mm",
    ]
    # omit_gap leaves the gap the sensor just measured. Sending GAP 3 mm
    # would replace that measurement with the unmeasured factory assumption.
    if not omit_gap:
        lines.append(f"GAP {gap_mm:g} mm, 0 mm")
    lines.extend(
        [
            f"SPEED {speed_ips:g}",
            f"DENSITY {density}",
            f"DIRECTION {int(direction)}",
            f"SHIFT {shift_x},{shift_y}",
            f"REFERENCE {ref_x},{ref_y}",
        ]
    )
    if home_before_print:
        # TSPL2 HOME feeds to the sensor origin. Size is already in this job.
        # Gap must already be known to the printer; this path does not send GAP.
        lines.append("HOME")
    lines.append("CLS")
    body = ("\r\n".join(lines) + "\r\n").encode("ascii")
    body += bitmap_tspl(img, 0, 0)
    body += f"PRINT 1,{copies}\r\n".encode("ascii")
    if omit_gap and b"GAP " in body.split(b"BITMAP", 1)[0]:
        raise ValueError("omit_gap still emitted GAP")
    if b"OFFSET" in body:
        raise ValueError("OFFSET must not be sent with SHIFT")
    return body


OFFICE_SERVICE_ROLLS = (
    ("THERMO-ECO-75x120", 75.0, 120.0),
    ("THERMO-ECO-100x50", 100.0, 50.0),
)


def service_exact_map() -> dict[tuple[str, str], bytes]:
    """The only sensor commands the app may build. Keys are (media_id, action)."""
    out: dict[tuple[str, str], bytes] = {}
    for media_id, width, height in OFFICE_SERVICE_ROLLS:
        for action in ("gapdetect", "formfeed"):
            out[(media_id, action)] = media_sensor_job(width, height, action)
    return out


def media_sensor_job(width_mm: float, height_mm: float, action: str) -> bytes:
    """Blank-media command. No bitmap, no SHIFT, no OFFSET, no factory reset.

    gapdetect: TSPL GAPDETECT with x,y omitted, so the printer measures the
    paper length and the gap. SIZE is the owner-specified roll, not a sensor
    reading. HOME then feeds to the origin the sensor just found.
    formfeed: one label to the next start. SIZE is required by the manual.
    Neither command sends GAP, so an unmeasured 3 mm is not written over a
    measurement the printer just stored.
    """
    if action not in ("gapdetect", "formfeed"):
        raise ValueError("action must be gapdetect or formfeed")
    if width_mm <= 0 or height_mm <= 0:
        raise ValueError("media size required")
    lines = [
        "SET RIBBON OFF",
        f"SIZE {width_mm:g} mm, {height_mm:g} mm",
        "GAPDETECT" if action == "gapdetect" else "FORMFEED",
    ]
    if action == "gapdetect":
        lines.append("HOME")
    text = "\r\n".join(lines) + "\r\n"
    banned = ("SHIFT", "OFFSET", "PRINT", "BLINE", "BITMAP", "GAP ", "INITIALPRINTER", "SELFTEST")
    for word in banned:
        if word in text:
            raise ValueError(f"media job contains {word}")
    return text.encode("ascii")
