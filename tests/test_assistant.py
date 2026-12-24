import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.assistant import _from_model_payload
from studio.model import blank_document


def test_tool_choice_is_not_a_model_coordinate_success():
    current = blank_document("THERMO-ECO-100x50", "Инструмент")
    current["objects"] = [{
        "id": "name", "type": "text", "name": "Название", "x_mm": 4, "y_mm": 4,
        "w_mm": 40, "h_mm": 10, "z": 1, "text": "Кабель", "font": "PT Sans",
        "size_pt": 14, "bold": True, "align": "left", "valign": "middle",
        "color": "black", "fill": "transparent", "wrap": True,
    }]
    result = _from_model_payload({
        "tools": [
            {"name": "place_qr", "anchor": "top-right", "value": "https://example.com"},
            {"name": "place_relative", "id": "qr-tool", "of": "name", "side": "right", "gap_mm": 2},
        ],
        "note": "модель не должна диктовать миллиметры",
    }, current, "THERMO-ECO-75x120", "Размести QR справа от названия")
    assert result["source"] == "instrument"
    assert result["status"] == "instrument"
    assert result["print_executed"] is False
    qr = next(obj for obj in result["document"]["objects"] if obj["type"] == "qr")
    assert qr["x_mm"] == 46
    assert qr["y_mm"] == 4
    assert "place_qr" in result["note"]
    assert "самостоятельный" in result["note"]


if __name__ == "__main__":
    test_tool_choice_is_not_a_model_coordinate_success()
    print("assistant tools ok")
