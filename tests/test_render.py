import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.tspl import bitmap_to_image, build_label_job
from engine.formats import profile_for
from studio.model import blank_document, validate_document
from studio.render import render_document

FONTS = ROOT / "static" / "fonts"


def _doc():
    doc = blank_document("THERMO-ECO-100x50", "Проверка")
    doc["objects"] = [
        {
            "id": "t1", "type": "text", "x_mm": 4, "y_mm": 2, "w_mm": 90, "h_mm": 12,
            "rotation": 0, "z": 1, "text": "Кабель HDMI 2 м ₽", "font": "PT Sans",
            "size_pt": 14, "bold": True, "align": "left", "valign": "middle",
            "color": "black", "fill": "transparent", "wrap": True,
        },
        {
            "id": "b1", "type": "barcode", "x_mm": 8, "y_mm": 18, "w_mm": 70, "h_mm": 18,
            "rotation": 0, "z": 2, "symbology": "code128", "value": "HDMI-2M",
            "module_dots": 2, "human": True, "human_pos": "bottom", "human_pt": 8,
        },
        {
            "id": "q1", "type": "qr", "x_mm": 80, "y_mm": 16, "w_mm": 16, "h_mm": 16,
            "rotation": 0, "z": 3, "symbology": "qr", "value": "https://example.com/label",
            "module_dots": 2, "ecc": "M", "human": False,
        },
    ]
    clean, errors = validate_document(doc)
    assert not errors, errors
    return clean


def test_codes_roundtrip_and_header():
    doc = _doc()
    img, report = render_document(doc, {}, FONTS, lambda _asset: None)
    assert report["errors"] == [], report
    assert {item["expected"] for item in report["codes"]} <= set(report["decoded"])
    profile = profile_for("THERMO-ECO-100x50")
    job = build_label_job(
        img, 100, 50, 1,
        gap_mm=profile["gap_mm"], density=profile["density"], direction=profile["direction"],
        speed_ips=profile["speed_ips"], shift_x_dots=profile["shift_x_dots"], shift_y_dots=profile["shift_y_dots"],
        omit_gap=False, home_before_print=False,
    )
    header = job.split(b"BITMAP", 1)[0]
    assert b"SHIFT -9,17" in header
    assert b"GAP 3 mm, 0 mm" in header
    assert b"SPEED 4" in header
    assert b"DENSITY 8" in header
    assert b"HOME" not in header
    assert b"PRINT 1,1" in job
    back = bitmap_to_image(job, 800, 400)
    assert back.size == img.size
    assert back.tobytes() == img.tobytes()


def test_tall_profile_omits_gap():
    doc = blank_document("THERMO-ECO-75x120", "Высокая")
    doc["objects"] = [{
        "id": "t", "type": "text", "x_mm": 4, "y_mm": 4, "w_mm": 66, "h_mm": 10,
        "z": 1, "text": "Склад", "font": "PT Sans", "size_pt": 16, "bold": True,
    }]
    clean, errors = validate_document(doc)
    assert not errors
    img, report = render_document(clean, {}, FONTS, lambda _a: None)
    assert report["errors"] == [], report
    profile = profile_for("THERMO-ECO-75x120")
    job = build_label_job(
        img, 75, 120, 1,
        density=profile["density"], speed_ips=profile["speed_ips"],
        shift_x_dots=profile["shift_x_dots"], shift_y_dots=profile["shift_y_dots"],
        omit_gap=profile["keep_calibrated_gap"], home_before_print=profile["keep_calibrated_gap"],
    )
    header = job.split(b"BITMAP", 1)[0]
    assert b"GAP " not in header
    assert b"SHIFT 0,0" in header
    assert b"HOME" in header
    assert b"PRINT 1,1" in job


def test_autofit_shrinks_and_warns():
    doc = blank_document("THERMO-ECO-100x50", "Подбор")
    doc["objects"] = [{
        "id": "fit", "type": "text", "x_mm": 2, "y_mm": 2, "w_mm": 50, "h_mm": 10,
        "text": "Очень длинная кириллическая строка для узкого блока",
        "font": "PT Sans", "size_pt": 36, "autofit": True, "min_pt": 6, "wrap": True,
    }]
    clean, errors = validate_document(doc)
    assert not errors
    _img, report = render_document(clean, {}, FONTS, lambda _asset: None)
    assert "overflow:fit" not in report["errors"], report
    tight = blank_document("THERMO-ECO-100x50", "Тесно")
    tight["objects"] = [{
        "id": "tight", "type": "text", "x_mm": 2, "y_mm": 2, "w_mm": 20, "h_mm": 3,
        "text": "Непомещающаяся строка без переноса",
        "font": "PT Sans", "size_pt": 28, "autofit": True, "min_pt": 16, "wrap": False,
    }]
    clean, errors = validate_document(tight)
    _img, report = render_document(clean, {}, FONTS, lambda _asset: None)
    assert "overflow:tight" in report["errors"]


def test_substitute_uses_filled_values_without_declared_variables():
    from studio.model import substitute
    text, warnings = substitute("{{name}}", {"name": "Кабель HDMI 3 м"}, [])
    assert text == "Кабель HDMI 3 м"
    assert warnings == []
    leftover, warnings = substitute("{{sku}}", {}, [])
    assert leftover == "{{sku}}"
    assert warnings


def test_retail_codes_decode_from_raster():
    from studio.codes import decode_image, normalize_payload, render_code
    cases = (
        ("ean13", "4600000000015"),
        ("ean8", "46000019"),
        ("upca", "012345678905"),
        ("code39", "HDMI-3M"),
        ("datamatrix", "INV-2041"),
    )
    for kind, value in cases:
        image, encoded, error = render_code(kind, value, 3, 460, 180)
        assert error is None, (kind, error, encoded)
        found = decode_image(image)
        assert value in found or encoded in found, (kind, found, encoded)
    refused, reason = normalize_payload("gs1-datamatrix", "0104600000000015")
    assert refused is None and "GS1" in reason
    bad, reason = normalize_payload("ean8", "46000016")
    assert bad is None and "EAN-8" in reason


if __name__ == "__main__":
    test_codes_roundtrip_and_header()
    test_retail_codes_decode_from_raster()
    test_tall_profile_omits_gap()
    test_autofit_shrinks_and_warns()
    test_substitute_uses_filled_values_without_declared_variables()
    print("render ok")
