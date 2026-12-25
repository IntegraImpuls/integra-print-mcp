import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image

from engine.tspl import _pack_1bit, bitmap_to_image, bitmap_tspl, parse_bitmap


def _job(width_bytes, height, payload, *, x=0, y=0, mode=0):
    return f"BITMAP {x},{y},{width_bytes},{height},{mode},".encode() + payload + b"\r\n"


def test_pillow_pack_matches_independent_msb_first_pattern_at_byte_boundaries():
    # Exercise every tail length around byte boundaries. Expected bytes are
    # assembled directly from the specified TSPL bit positions, not Pillow.
    for width in (1, 7, 8, 9, 15, 16, 17, 31, 32, 33):
        height = 3
        image = Image.new("1", (width, height), 255)
        black_points = {(0, 0), (width - 1, 1), (width // 2, 2)}
        for point in black_points:
            image.putpixel(point, 0)
        row_bytes = (width + 7) // 8
        expected = bytearray(row_bytes * height)
        for y in range(height):
            for x in range(width):
                if (x, y) not in black_points:
                    expected[y * row_bytes + x // 8] |= 0x80 >> (x % 8)
        assert _pack_1bit(image) == bytes(expected)
        assert parse_bitmap(bitmap_tspl(image))[-1] == bytes(expected)
        decoded = bitmap_to_image(bitmap_tspl(image), width, height)
        assert {p for p in black_points if decoded.getpixel(p) == 0} == black_points
        assert decoded.tobytes() == image.tobytes()


def test_decoder_accepts_extra_declared_row_stride():
    # Two declared bytes per row although one is enough for the 5 pixel image.
    # The padding bytes must not leak into the next decoded row.
    payload = bytes((0x40, 0x00, 0xBF, 0x00))
    decoded = bitmap_to_image(_job(2, 2, payload), 5, 2)
    assert [decoded.getpixel((x, y)) == 0 for y in range(2) for x in range(5)] == [
        True, False, True, True, True,
        False, True, False, False, False,
    ]


def test_zero_sized_images_round_trip():
    for size in ((0, 0), (0, 3), (9, 0)):
        image = Image.new("1", size, 255)
        job = bitmap_tspl(image)
        decoded = bitmap_to_image(job, *size)
        assert decoded.size == size
        assert parse_bitmap(job)[-1] == b""


def test_decoder_retains_header_validation():
    valid_payload = b"\x00"
    for job, width, height, message in (
        (b"PRINT 1,1\r\n", 1, 1, "missing"),
        (_job(1, 1, b"")[:-2], 1, 1, "payload"),
        (_job(1, 1, valid_payload, x=1), 1, 1, "origin"),
        (_job(1, 1, valid_payload, mode=1), 1, 1, "mode"),
        (_job(0, 1, b""), 1, 1, "size"),
    ):
        try:
            bitmap_to_image(job, width, height)
        except ValueError as exc:
            assert message in str(exc)
        else:
            raise AssertionError(f"expected {message} validation")


def test_parse_bitmap_rejects_truncated_header():
    try:
        parse_bitmap(b"BITMAP 0,0,1")
    except ValueError as exc:
        assert "truncated" in str(exc)
    else:
        raise AssertionError("expected truncated header validation")


def test_solid_images():
    for width in (*range(1, 34), 600, 800):
        for color in (0, 255):
            image = Image.new("1", (width, 5), color)
            row = (width + 7) // 8
            bits = ((1 << width) - 1 if color else 0) << (row * 8 - width)
            assert _pack_1bit(image) == bits.to_bytes(row, "big") * 5
            assert bitmap_to_image(bitmap_tspl(image), width, 5).tobytes() == image.tobytes()


if __name__ == "__main__":
    for name in sorted(globals()):
        if name.startswith("test_"):
            globals()[name]()
    print("tspl ok")
