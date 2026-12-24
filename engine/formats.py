"""Thermal label formats. Canvas uses TSC 8 dots/mm at 203 dpi.

SPEED, DENSITY and SHIFT below are example profiles from one calibrated
TSC TE200. They are not factory defaults and are not universal.
"""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

# TSC TE200 programming manual: 203 dpi → 1 mm = 8 dots.
DOTS_PER_MM = 8
DPI = 203
MAX_WIDTH_MM = 108.0
MAX_HEIGHT_MM = 177.0

# Factory defaults after TE200 initialization (TSC user manual).
# The example rolls below are not sensor measurements.
PRINTER_FACTORY = {
    "print_method": "direct_thermal",
    "speed_ips": 5,
    "density": 8,
    "gap_mm": 3.0,
    "gap_mm_min": 2.0,
    "offset_x_mm": 0.0,
    "offset_y_mm": 0.0,
    "direction": 0,
    # SHIFT 0,0 is the comparison baseline. It is not a measured registration.
    "shift_x_dots": 0,
    "shift_y_dots": 0,
    "sensor": "gap",
    "source": "TSC TE200 user manual factory defaults after initialization",
    "sensor_measured": False,
}

# Historical candidate. Not a factory default and not a measured roll.
# Applied only as TSPL SHIFT. REFERENCE stays 0,0 and the bitmap stays at 0,0.
# Do not also pad the raster.
# On the development printer, positive SHIFT X at DIRECTION 0 moved the image
# left, opposite a naive reading of the TSPL +X axis. Positive SHIFT Y moved
# it down. Calibrate your own machine. Do not treat these numbers as universal.
HISTORICAL_SHIFT_CANDIDATE = {
    "shift_x_dots": 9,
    "shift_y_dots": 17,
    "speed_ips": 4,
    "density": 8,
    "source": "Historical candidate from one printer. Not the shipped default.",
}

# Example profile for THERMO-ECO-100x50 on one calibrated TSC TE200.
# SHIFT -9,17, SPEED 4, DENSITY 8. Not a factory default.
# On that printer, positive SHIFT X at DIRECTION 0 moves the image left.
# Positive SHIFT Y moves it down. SHIFT is absolute from 0,0.
# Restore the factory comparison profile from PRINTER_FACTORY (SPEED 5, SHIFT 0,0).
# Do not copy this profile onto 75×120. Calibrate your own roll.
APPROVED_100x50 = {
    "format_id": "THERMO-ECO-100x50",
    "shift_x_dots": -9,
    "shift_y_dots": 17,
    "speed_ips": 4,
    "density": 8,
    "gap_mm": 3.0,
    "direction": 0,
    "reference_x": 0,
    "reference_y": 0,
    "source": "Example profile for one TSC TE200, 100x50 mm. Calibrate before production use.",
    "restore": "PRINTER_FACTORY",
}
EXAMPLE_100x50 = APPROVED_100x50

# Independent example profile for 75×120 mm.
# SHIFT is 0,0 on purpose. It is not the 100×50 correction and must not
# become -9,17. Gap millimetres are not a sensor reading.
# Calibration is a separate confirmed action. It must not set
# sensor_measured and must not copy SHIFT from 100×50.
WORKING_75x120 = {
    "format_id": "THERMO-ECO-75x120",
    "shift_x_dots": 0,
    "shift_y_dots": 0,
    "speed_ips": 4,
    "density": 8,
    "gap_mm": 3.0,
    "gap_measured": False,
    "direction": 0,
    "reference_x": 0,
    "reference_y": 0,
    "source": "Example profile for one TSC TE200, 75x120 mm. SHIFT 0,0. Gap is not a sensor reading.",
    "inherits_100x50": False,
    "keep_calibrated_gap": True,
}

# Absence means the factory profile. build_label_job does not read this table.
# The web app applies the entry for the job's own format_id only.
FORMAT_REGISTRATION = {
    "THERMO-ECO-100x50": APPROVED_100x50,
    "THERMO-ECO-75x120": WORKING_75x120,
}

FORMATS = {
    "THERMO-ECO-100x50": {
        "id": "THERMO-ECO-100x50",
        "name_ru": "Термоэтикетка ЭКО 100×50 мм",
        "short_ru": "Термо ЭКО 100×50",
        "width_mm": 100.0,
        "height_mm": 50.0,
        "canvas_dots": [800, 400],
        "print_method": "direct_thermal",
        "default": True,
    },
    "THERMO-ECO-75x120": {
        "id": "THERMO-ECO-75x120",
        "name_ru": "Термоэтикетка ЭКО 75×120 мм",
        "short_ru": "Термо ЭКО 75×120",
        "width_mm": 75.0,
        "height_mm": 120.0,
        "canvas_dots": [600, 960],
        "print_method": "direct_thermal",
        "default": False,
    },
}

DEFAULT_FORMAT_ID = "THERMO-ECO-100x50"


def catalog() -> dict:
    return {
        "default_id": DEFAULT_FORMAT_ID,
        "dots_per_mm": DOTS_PER_MM,
        "dpi": DPI,
        "max_width_mm": MAX_WIDTH_MM,
        "max_height_mm": MAX_HEIGHT_MM,
        "printer": deepcopy(PRINTER_FACTORY),
        "format_profiles": format_profiles(),
        "formats": list(FORMATS.values()),
        "ai_rules": [
            "Use only THERMO-ECO-100x50 or THERMO-ECO-75x120 unless the user names another size.",
            "Never invent SKU, barcode, QR or product attributes. Leave fields null if missing.",
            "Copy sku only from an explicit Артикул: line. Never copy a barcode into sku.",
            "Warn if text or barcode may overflow the chosen canvas.",
            "Final raster, placement and barcodes are produced by deterministic code, not the model.",
        ],
    }


def profile_for(format_id: str | None) -> dict:
    """Working defaults for one format. Unknown formats stay on the factory profile."""
    base = deepcopy(PRINTER_FACTORY)
    reg = FORMAT_REGISTRATION.get(format_id or "")
    if not reg:
        base["profile"] = "factory"
        base["profile_format"] = format_id
        return base
    for key in ("speed_ips", "density", "shift_x_dots", "shift_y_dots", "gap_mm", "direction"):
        if key in reg and reg[key] is not None:
            base[key] = reg[key]
    base["profile"] = "approved"
    base["profile_format"] = format_id
    base["sensor_measured"] = False
    base["gap_measured"] = bool(reg.get("gap_measured", False))
    base["inherits_100x50"] = bool(reg.get("inherits_100x50", False))
    # The calibrated 75×120 roll must not be overwritten by GAP 3 mm.
    # 100×50 still emits the factory GAP line. The client cannot change this.
    base["keep_calibrated_gap"] = bool(reg.get("keep_calibrated_gap", False))
    return base


def format_profiles() -> dict:
    return {
        "THERMO-ECO-100x50": profile_for("THERMO-ECO-100x50"),
        "THERMO-ECO-75x120": profile_for("THERMO-ECO-75x120"),
    }


def write_profile_snapshots(dest) -> None:
    """Save the approved 100×50 profile and the factory restore profile."""
    path = Path(dest)
    path.mkdir(parents=True, exist_ok=True)
    factory = deepcopy(PRINTER_FACTORY)
    factory["role"] = "restore"
    (path / "factory.json").write_text(
        json.dumps(factory, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    approved = dict(APPROVED_100x50)
    approved["role"] = "approved-working"
    approved["accepted_on"] = "example"
    (path / "THERMO-ECO-100x50.json").write_text(
        json.dumps(approved, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    tall = dict(WORKING_75x120)
    tall["role"] = "approved-working"
    tall["accepted_on"] = "example"
    tall["note"] = (
        "Example profile. SHIFT 0,0 is explicit and is not the 100×50 correction. "
        "Gap 3 mm is the factory assumption, not a measurement. Ordinary jobs omit the GAP line and send HOME."
    )
    (path / "THERMO-ECO-75x120.json").write_text(
        json.dumps(tall, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def get_format(format_id: str | None) -> dict | None:
    if not format_id:
        return None
    return FORMATS.get(str(format_id).strip())


def match_format(width_mm: float, height_mm: float) -> dict | None:
    for fmt in FORMATS.values():
        if abs(fmt["width_mm"] - float(width_mm)) < 0.15 and abs(fmt["height_mm"] - float(height_mm)) < 0.15:
            return fmt
    return None


def suggest_format(name: str = "", sku: str = "", barcode: str = "", qr: str = "") -> str:
    """Hint only. Never overrides an explicit format_id on a job."""
    n = len((name or "").strip())
    extra = bool((sku or "").strip()) + bool((barcode or "").strip()) + bool((qr or "").strip())
    if n > 48 or extra >= 3:
        return "THERMO-ECO-75x120"
    return DEFAULT_FORMAT_ID
